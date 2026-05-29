import os
import uuid
import io
import zipfile
import asyncio
import json as json_mod
import aiofiles
from concurrent.futures import ThreadPoolExecutor
from fastapi import FastAPI, UploadFile, File, Form
from fastapi.responses import StreamingResponse, JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

import config
from pipeline import analyze, generate, generate_homework, PipelineError, get_progress, _set_progress, _clear_progress
from extractor import ExtractionError
from llm_client import generate as llm_generate, LLMError
from prompts import build_chat_prompt, parse_build_output

app = FastAPI(title="文档智能处理系统")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

os.makedirs(config.UPLOAD_DIR, exist_ok=True)

# session_id -> session_dir (for download routes)
_sessions = {}

# session_id -> analysis state dict (for chat + generate)
_states = {}

# session_id -> chat history list of {role, content}
_chat_histories = {}

# task_id -> {status, result, error}
_tasks = {}

# thread pool for running blocking pipeline
_thread_pool = ThreadPoolExecutor(max_workers=8)

# Concurrency gate: prevent more than MAX_GENERATE concurrent generate tasks
_MAX_GENERATE = 8
_generate_slots = asyncio.Semaphore(_MAX_GENERATE)

# Ordered queue for frontend position display
_generate_queue_order: list = []  # session_id in FIFO order
_generate_active_ids: set = set()

# ═══════════════════════════════════════════
# Pydantic models
# ═══════════════════════════════════════════

class ChatRequest(BaseModel):
    message: str
    outline: list | None = None  # current outline (client may send to sync)

class GenerateRequest(BaseModel):
    type: str  # "homework" or "report"
    outline: list | None = None  # custom outline from chat
    quality: str = "medium"  # report quality: low / medium / high

# ═══════════════════════════════════════════
# Endpoints
# ═══════════════════════════════════════════

@app.post("/upload")
async def upload(
    file: UploadFile = File(...),
    type: str = Form(...),
    data_file: UploadFile | None = None,
    quality: str = Form("medium"),
):
    if type not in ("homework", "report"):
        return JSONResponse(status_code=400, content={"error": "无效的处理模式"})

    ext = file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
    if ext not in config.ALLOWED_EXTENSIONS:
        return JSONResponse(status_code=400, content={"error": f"不支持 .{ext}"})

    body = await file.read()
    if len(body) > config.MAX_FILE_SIZE:
        return JSONResponse(status_code=413, content={"error": "文件过大"})

    file_id = uuid.uuid4().hex
    tmp_path = os.path.join(config.UPLOAD_DIR, f"{file_id}.{ext}")
    async with aiofiles.open(tmp_path, "wb") as f:
        await f.write(body)

    data_tmp_path = None
    if data_file and data_file.filename:
        data_ext = data_file.filename.rsplit(".", 1)[-1].lower() if "." in data_file.filename else ""
        if data_ext not in config.DATA_ALLOWED_EXTENSIONS:
            return JSONResponse(status_code=400, content={"error": f"不支持的数据格式 .{data_ext}"})
        data_body = await data_file.read()
        if len(data_body) > config.MAX_FILE_SIZE:
            return JSONResponse(status_code=400, content={"error": "数据文件过大"})
        data_tmp_path = os.path.join(config.UPLOAD_DIR, f"{file_id}_data.{data_ext}")
        async with aiofiles.open(data_tmp_path, "wb") as f:
            await f.write(data_body)

    # Create session and run Phase 1 immediately
    session_id = uuid.uuid4().hex[:12]
    session_dir = os.path.join(config.UPLOAD_DIR, "outputs", session_id)
    os.makedirs(session_dir, exist_ok=True)

    # Move uploaded files to session dir
    doc_dst = os.path.join(session_dir, f"doc.{ext}")
    os.replace(tmp_path, doc_dst)

    data_dst = None
    if data_tmp_path:
        data_ext = os.path.splitext(data_tmp_path)[1]
        data_dst = os.path.join(session_dir, f"data{data_ext}")
        os.replace(data_tmp_path, data_dst)

    _sessions[session_id] = session_dir

    if quality not in config.QUALITY_PRESETS:
        quality = config.DEFAULT_QUALITY

    # Run Phase 1 in thread pool
    loop = asyncio.get_running_loop()
    try:
        state = await loop.run_in_executor(
            _thread_pool,
            lambda: analyze(session_id, type, doc_dst, data_dst)
        )
        _states[session_id] = state
        state["quality"] = quality  # store for Phase 3
        _chat_histories[session_id] = [{
            "role": "assistant",
            "content": f"分析完成。我识别了文档的核心问题并生成了报告结构大纲。\n\n**分析方法**：{state['analysis'][:200]}...",
        }]
        return {
            "session_id": session_id,
            "status": "analyzed",
            "analysis": state["analysis"],
            "outline": state["outline"],
            "has_r": state["has_r"],
        }
    except ExtractionError as e:
        return JSONResponse(status_code=400, content={"error": str(e)})
    except PipelineError as e:
        return JSONResponse(status_code=400, content={"error": str(e)})
    except LLMError as e:
        return JSONResponse(status_code=500, content={"error": str(e)})
    except Exception as e:
        import traceback
        return JSONResponse(status_code=500, content={"error": traceback.format_exc()[-300:]})


@app.post("/chat/{session_id}")
async def chat(session_id: str, req: ChatRequest):
    state = _states.get(session_id)
    if not state:
        return JSONResponse(status_code=404, content={"error": "会话不存在，请重新上传"})

    history = _chat_histories.get(session_id, [])

    # Build outline JSON (use client-sent or stored)
    current_outline = req.outline if req.outline else state.get("outline", [])
    outline_str = json_mod.dumps(current_outline, ensure_ascii=False)

    # Build chat prompt
    chat_sys, chat_usr = build_chat_prompt(
        text=state.get("text", ""),
        analysis=state.get("analysis", ""),
        outline=outline_str,
        history=json_mod.dumps(history[-3:], ensure_ascii=False),  # last 3 messages for speed
        message=req.message,
    )

    # Call LLM
    try:
        loop = asyncio.get_running_loop()
        raw = await loop.run_in_executor(
            _thread_pool,
            lambda: llm_generate(chat_sys, chat_usr, max_tokens=config.LLM_CHAT_MAX_TOKENS, temperature=0.7)
        )
    except LLMError as e:
        return JSONResponse(status_code=500, content={"error": f"对话失败: {e}"})

    # Parse response
    try:
        json_text = parse_build_output(raw)
        result = json_mod.loads(json_text)
    except Exception:
        # Fallback: treat raw as plain text reply
        result = {"reply": raw or "抱歉，我没能理解。", "outline": current_outline, "action": "chat"}

    reply = result.get("reply", "")
    new_outline = result.get("outline", current_outline)
    action = result.get("action", "chat")

    # Update stored state
    state["outline"] = new_outline
    history.append({"role": "user", "content": req.message})
    history.append({"role": "assistant", "content": reply})
    _chat_histories[session_id] = history

    return {
        "reply": reply,
        "outline": new_outline,
        "action": action,
    }


@app.post("/generate/{session_id}")
async def generate_doc(session_id: str, req: GenerateRequest):
    state = _states.get(session_id)
    if not state:
        return JSONResponse(status_code=404, content={"error": "会话不存在"})

    if req.type not in ("homework", "report"):
        return JSONResponse(status_code=400, content={"error": "无效的处理模式"})

    state["mode"] = req.type
    if req.quality and req.quality in config.QUALITY_PRESETS:
        state["quality"] = req.quality
    custom_outline = req.outline

    task_id = session_id
    _tasks[task_id] = {"status": "queued", "result": None, "error": None}
    # Add to ordered queue
    _generate_queue_order.append(task_id)

    # Estimate: if semaphore is locked, we'll queue
    slots_full = _generate_slots.locked()
    if slots_full:
        pos = _generate_queue_order.index(task_id) + 1 - len(_generate_active_ids)
        pos = max(pos, 1)
        _set_progress(task_id, phase="queued", message=f"正在排队等待，前方 {pos} 个任务...", sections_done=[], section_current=0, section_total=len(req.outline or []))
    else:
        _set_progress(task_id, phase="r_analysis", message="正在启动生成流程...", sections_done=[], section_current=0, section_total=len(req.outline or []))

    async def _bg_generate():
        loop = asyncio.get_running_loop()
        try:
            # Acquire slot (may wait here if all slots busy)
            async with _generate_slots:
                _generate_active_ids.add(task_id)
                if task_id in _generate_queue_order:
                    _generate_queue_order.remove(task_id)
                _tasks[task_id] = {"status": "processing", "result": None, "error": None}
                if state.get("mode") == "homework":
                    pipeline_fn = lambda: generate_homework(state, custom_outline)
                else:
                    pipeline_fn = lambda: generate(state, custom_outline)

                sid, sdir, has_r, has_images = await loop.run_in_executor(
                    _thread_pool, pipeline_fn
                )
                result = {
                    "session_id": sid,
                    "has_r": has_r,
                    "has_images": has_images,
                    "docx_url": f"/download/{sid}/report.pdf",
                    "r_url": f"/download/{sid}/analysis.R" if has_r else None,
                    "images_url": f"/download/{sid}/images.zip" if has_images else None,
                }
                if state.get("mode") == "homework":
                    result["docx_url"] = f"/download/{sid}/homework.docx"
                _tasks[task_id] = {"status": "done", "result": result, "error": None}
        except PipelineError as e:
            _clear_progress(task_id)
            _tasks[task_id] = {"status": "error", "result": None, "error": str(e)}
        except LLMError as e:
            _clear_progress(task_id)
            _tasks[task_id] = {"status": "error", "result": None, "error": str(e)}
        except Exception as e:
            import traceback
            _clear_progress(task_id)
            _tasks[task_id] = {"status": "error", "result": None, "error": traceback.format_exc()[-300:]}
        finally:
            _generate_active_ids.discard(task_id)
            if task_id in _generate_queue_order:
                _generate_queue_order.remove(task_id)

    asyncio.create_task(_bg_generate())
    return {"task_id": task_id, "status": "queued" if _generate_slots.locked() else "processing"}


@app.get("/task/{task_id}")
async def task_status(task_id: str):
    task = _tasks.get(task_id)
    if not task:
        return JSONResponse(status_code=404, content={"error": "任务不存在"})
    progress = get_progress(task_id)
    result = dict(task)
    if progress:
        result["progress"] = progress
    # Dynamically compute queue position
    if task_id in _generate_queue_order and task.get("status") == "queued":
        pos = _generate_queue_order.index(task_id) + 1
        result["queue"] = {"position": pos, "total_queued": len(_generate_queue_order)}
    return result


@app.get("/download/{session_id}/{filename:path}")
async def download_file(session_id: str, filename: str):
    """Download output files by session."""
    session_dir = _sessions.get(session_id)
    if not session_dir or not os.path.isdir(session_dir):
        return JSONResponse(status_code=404, content={"error": "会话不存在"})

    # images.zip — create on the fly
    if filename == "images.zip":
        images = []
        for root, _, files in os.walk(session_dir):
            for f in files:
                if f.lower().endswith(('.png', '.jpg', '.jpeg')):
                    images.append(os.path.join(root, f))
        if not images:
            return JSONResponse(status_code=404, content={"error": "没有图片"})

        zip_buf = io.BytesIO()
        with zipfile.ZipFile(zip_buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for img in sorted(images, key=os.path.getmtime):
                zf.write(img, os.path.basename(img))
        zip_buf.seek(0)
        return StreamingResponse(zip_buf, media_type="application/zip",
            headers={"Content-Disposition": "attachment; filename=images.zip"})

    # Other files
    file_path = os.path.join(session_dir, filename)
    if filename == "report.pdf":
        file_path = os.path.join(session_dir, "output.pdf")
    if filename == "homework.docx":
        file_path = os.path.join(session_dir, "output.docx")
    if not os.path.exists(file_path):
        return JSONResponse(status_code=404, content={"error": "文件不存在"})

    ext = os.path.splitext(filename)[1].lower()
    media = {
        ".pdf": "application/pdf",
        ".r": "text/plain",
        ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    }
    return FileResponse(file_path, media_type=media.get(ext, "application/octet-stream"),
        filename=filename)


@app.get("/health")
async def health():
    return {"status": "ok"}


frontend_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "前端")
if os.path.isdir(frontend_dir):
    app.mount("/", StaticFiles(directory=frontend_dir, html=True), name="frontend")

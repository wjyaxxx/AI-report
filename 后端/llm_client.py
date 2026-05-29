from openai import OpenAI
import config


class LLMError(Exception):
    pass


def generate(system_prompt: str, user_prompt: str, max_tokens: int = None, temperature: float = None) -> str:
    if not config.DEEPSEEK_API_KEY or not config.DEEPSEEK_API_KEY.strip():
        raise LLMError("API Key 未设置。请在启动时输入 DEEPSEEK_API_KEY，或设置系统环境变量后重试。")

    client = OpenAI(
        api_key=config.DEEPSEEK_API_KEY,
        base_url=config.DEEPSEEK_BASE_URL,
    )

    try:
        response = client.chat.completions.create(
            model=config.DEEPSEEK_MODEL,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=temperature if temperature is not None else config.LLM_TEMPERATURE,
            max_tokens=max_tokens if max_tokens is not None else config.LLM_MAX_TOKENS,
            stream=False,
        )

        content = response.choices[0].message.content
        if not content:
            raise LLMError("LLM 返回空内容")
        return content

    except LLMError:
        raise
    except Exception as e:
        error_msg = str(e)
        if "401" in error_msg or "authentication" in error_msg.lower():
            raise LLMError("API Key 无效，请检查 DEEPSEEK_API_KEY 环境变量")
        if "429" in error_msg:
            raise LLMError("API 请求频率超限，请稍后重试")
        if "timeout" in error_msg.lower():
            raise LLMError("LLM 请求超时，请稍后重试")
        raise LLMError(f"LLM 调用失败: {error_msg}")

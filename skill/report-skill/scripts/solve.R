# R Analysis Script (Reference)
# ============================================================
# Copy and customize for your specific analysis.
# Key conventions:
#   - No main= titles on plots (captions go in the docx)
#   - Use clean margins: par(mar=c(4.5,4.5,2,4.5), mgp=c(3,1,0))
#   - Output PNG at 150 DPI, width/height in inches
#   - Color scheme: #0072B2 (blue) and #D55E00 (orange/red)
# ============================================================

library(deSolve)

# ---- Data ----
years <- 2000:2019
owls <- c( ... )   # your data
mice <- c( ... )   # your data

out_dir <- "path/to/output"

# ---- Fig1: Observed data ----
png(file.path(out_dir, "fig1.png"), width=10, height=6, units="in", res=150)
par(mar=c(4.5,4.5,2,4.5), mgp=c(3,1,0))
plot(years, mice, type="o", col="#0072B2", pch=16, lwd=2, cex=1.2,
     xlab="Year", ylab="Mice population", ylim=c(0, max(mice)*1.2),
     cex.lab=1.3)
grid(col="gray90")
par(new=TRUE)
plot(years, owls, type="o", col="#D55E00", pch=17, lwd=2, cex=1.2,
     axes=FALSE, xlab="", ylab="", ylim=c(0, max(owls)*1.2))
axis(4, col="#D55E00", col.axis="#D55E00")
mtext("Owl population", side=4, line=3, col="#D55E00", cex=1.2)
legend("topleft", legend=c("Mice (prey)", "Owls (predator)"),
       col=c("#0072B2", "#D55E00"), pch=c(16,17), lwd=2, cex=1.1, bg="white")
dev.off()

# ---- Model definition ----
lv <- function(t, state, parms) {
  with(as.list(c(state, parms)), {
    dx <- alpha * x - beta * x * y
    dy <- delta * x * y - gamma * y - eps * y^2
    list(c(dx, dy))
  })
}

# ---- Parameter estimation (grid search) ----
times <- 0:(length(mice) - 1)
best <- list(rmse = Inf)

for (alpha in seq(0.40, 0.70, by = 0.05)) {
  for (beta in seq(0.002, 0.007, by = 0.001)) {
    for (delta in seq(0.0005, 0.003, by = 0.0005)) {
      for (gamma in seq(0.10, 0.40, by = 0.05)) {
        for (eps in seq(0, 0.002, by = 0.0005)) {
          p <- c(alpha = alpha, beta = beta, delta = delta, gamma = gamma, eps = eps)
          s <- c(x = mice[1], y = owls[1])
          out <- ode(y = s, times = times, func = lv, parms = p)
          if (nrow(out) == length(times)) {
            rmse <- sqrt(mean((out[, "x"] - mice)^2)) +
                    sqrt(mean((out[, "y"] - owls)^2))
            if (rmse < best$rmse) { best <- list(rmse = rmse, p = p) }
          }
        }
      }
    }
  }
}

params <- best$p
cat(sprintf("Params: a=%.4f b=%.5f d=%.5f g=%.4f e=%.5f RMSE=%.2f\n",
    params["alpha"], params["beta"], params["delta"],
    params["gamma"], params["eps"], best$rmse))

# ---- Simulate with best params ----
state <- c(x = mice[1], y = owls[1])
out <- ode(y = state, times = times, func = lv, parms = params)

# ---- Fig2: Model fit ----
png(file.path(out_dir, "fig2.png"), width = 10, height = 6, units = "in", res = 150)
par(mar = c(4.5, 4.5, 2, 4.5), mgp = c(3, 1, 0))
plot(years, mice, type = "p", col = "#0072B2", pch = 16, cex = 1.2,
     xlab = "Year", ylab = "Population",
     ylim = c(0, max(mice, owls, out[, "x"], out[, "y"]) * 1.1),
     cex.lab = 1.3)
grid(col = "gray90")
lines(years, out[, "x"], col = "#0072B2", lty = 2, lwd = 2)
points(years, owls, col = "#D55E00", pch = 17, cex = 1.2)
lines(years, out[, "y"], col = "#D55E00", lty = 2, lwd = 2)
legend("topright",
       legend = c("Mice observed", "Mice fitted", "Owls observed", "Owls fitted"),
       col = c("#0072B2", "#0072B2", "#D55E00", "#D55E00"),
       pch = c(16, NA, 17, NA), lty = c(NA, 2, NA, 2), lwd = 2, cex = 0.9, bg = "white")
dev.off()

# ---- Fig3: Phase portrait ----
# ... customize as needed ...

# ---- Save prediction table for docx inclusion ----
pred <- data.frame(year = ..., mice = ..., owls = ...)
write.csv(pred, file.path(out_dir, "predictions.csv"), row.names = FALSE)

cat("\nAll done!\n")

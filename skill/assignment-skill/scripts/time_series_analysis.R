# Time Series Analysis (Reference)
# ============================================================
# Standard pattern for seasonal time series assignment.
# Key conventions:
#   - No main= titles on plots (captions go in the docx)
#   - par(mar=c(4.5,4.5,2,4.5), mgp=c(3,1,0)) for clean margins
#   - PNG at 150 DPI, width/height in inches
#   - Color scheme: #0072B2 (blue) and #D55E00 (orange)
# ============================================================

library(forecast)
library(tseries)

out_dir <- "path/to/output"

# ---- Load Data ----
# Example: AirPassengers (1949-1960 monthly)
data(AirPassengers)
ap <- AirPassengers

# ---- Fig1: Time series plot ----
png(file.path(out_dir, "fig1_ts.png"), width=10, height=5, units="in", res=150)
par(mar=c(4,4,2,2), mgp=c(2.5,1,0))
plot(ap, main="", xlab="Year", ylab="Value",
     col="#0072B2", lwd=2, cex.lab=1.2)
grid(col="gray90")
abline(v=seq(1949,1961,by=1), col="gray70", lty=3)  # year markers
dev.off()

# ---- Fig2: Seasonal subseries ----
png(file.path(out_dir, "fig2_season.png"), width=10, height=5, units="in", res=150)
monthplot(ap, main="", xlab="Month", ylab="Value",
          col="#0072B2", lwd=1.5, cex.lab=1.2)
grid(col="gray90")
dev.off()

# ---- Fig3: Decomposition ----
ap_dec <- decompose(ap, type="multiplicative")
png(file.path(out_dir, "fig3_decomp.png"), width=10, height=8, units="in", res=150)
par(mar=c(3,4,2,2))
plot(ap_dec, col="#0072B2")
dev.off()

# ---- Fig4: STL ----
ap_stl <- stl(ap, s.window="periodic")
png(file.path(out_dir, "fig4_stl.png"), width=10, height=6, units="in", res=150)
plot(ap_stl, main="", col="#0072B2")
dev.off()

# ---- Fig5: ACF/PACF ----
png(file.path(out_dir, "fig5_acf.png"), width=10, height=8, units="in", res=150)
par(mfrow=c(2,2), mar=c(4,4,2,2), mgp=c(2.5,1,0))
acf(ap, lag.max=48, main="", col="#0072B2", lwd=2, ci.col="#D55E00")
pacf(ap, lag.max=48, main="", col="#0072B2", lwd=2, ci.col="#D55E00")
ap_diff <- diff(ap, lag=12)
acf(ap_diff, lag.max=36, main="", col="#0072B2", lwd=2, ci.col="#D55E00")
pacf(ap_diff, lag.max=36, main="", col="#0072B2", lwd=2, ci.col="#D55E00")
dev.off()

# ---- Holt-Winters ----
hw_add <- HoltWinters(ap, seasonal="additive")
hw_mult <- HoltWinters(ap, seasonal="multiplicative")
cat(sprintf("HW Add: a=%.4f b=%.4f g=%.4f SSE=%.2f\n",
    hw_add$alpha, hw_add$beta, hw_add$gamma, hw_add$SSE))
cat(sprintf("HW Mult: a=%.4f b=%.4f g=%.4f SSE=%.2f\n",
    hw_mult$alpha, hw_mult$beta, hw_mult$gamma, hw_mult$SSE))

# ---- Fig6: Holt-Winters fit ----
png(file.path(out_dir, "fig6_hw.png"), width=12, height=6, units="in", res=150)
par(mfrow=c(1,2), mar=c(4,4,2,2), mgp=c(2.5,1,0))
plot(ap, main="", xlab="Year", ylab="Value", col="#0072B2", lwd=1.5)
lines(hw_add$fitted[,1], col="#D55E00", lwd=1.5)
legend("topleft", c("Observed","Fitted"), col=c("#0072B2","#D55E00"), lwd=1.5, cex=0.9, bg="white")
plot(ap, main="", xlab="Year", ylab="Value", col="#0072B2", lwd=1.5)
lines(hw_mult$fitted[,1], col="#D55E00", lwd=1.5)
legend("topleft", c("Observed","Fitted"), col=c("#0072B2","#D55E00"), lwd=1.5, cex=0.9, bg="white")
dev.off()

# ---- ARIMA ----
arima_auto <- auto.arima(ap, seasonal=TRUE, stepwise=FALSE, approximation=FALSE)
cat(sprintf("ARIMA: %s AIC=%.2f\n", arima_auto$arma, AIC(arima_auto)))

# ---- Fig7: ARIMA residuals ----
png(file.path(out_dir, "fig7_diag.png"), width=10, height=8, units="in", res=150)
checkresiduals(arima_auto, main="", col="#0072B2")
dev.off()

# ---- Fig8: ARIMA fit ----
png(file.path(out_dir, "fig8_fit.png"), width=10, height=5, units="in", res=150)
plot(ap, main="", xlab="Year", ylab="Value", col="#0072B2", lwd=1.5)
lines(fitted(arima_auto), col="#D55E00", lwd=2)
grid(col="gray90")
legend("topleft", c("Observed","Fitted"), col=c("#0072B2","#D55E00"), lwd=c(1.5,2), cex=0.9, bg="white")
dev.off()

# ---- Fig9: Forecast ----
fc <- forecast(arima_auto, h=24)
png(file.path(out_dir, "fig9_forecast.png"), width=10, height=5, units="in", res=150)
plot(fc, main="", xlab="Year", ylab="Value",
     col="#0072B2", fcol="#D55E00", shadecols=rgb(0.8,0.6,0.2,0.2))
dev.off()

# ---- Model comparison ----
rmse_hw <- sqrt(mean((ap - hw_mult$fitted[,1])^2, na.rm=TRUE))
rmse_arima <- sqrt(mean((ap - fitted(arima_auto))^2, na.rm=TRUE))
cat(sprintf("\n=== Comparison ===\nHW RMSE=%.2f  ARIMA RMSE=%.2f\n", rmse_hw, rmse_arima))

# Save forecast table
fc_df <- data.frame(
  Month = 1:24,
  Forecast = as.numeric(fc$mean),
  Lo80 = as.numeric(fc$lower[,1]),
  Hi80 = as.numeric(fc$upper[,1])
)
write.csv(fc_df, file.path(out_dir, "forecast.csv"), row.names=FALSE)

cat("All done.\n")

report_plot <- function(tbl, group, cfg) {
  if (group == "predictions") {
    # One point per scoring row, with no new aggregation.
    p <- ggplot(tbl, aes(target_day, risk, colour = shop_id)) +
      geom_point(alpha = .65) +
      labs(title = cfg$labels[["risk"]], x = cfg$labels[[group]], colour = "Shop")
  } else {
    p <- ggplot(tbl, aes(category, on_time_rate)) +
      geom_col(fill = "#14766f", width = .66) +
      labs(title = cfg$labels[["on_time_rate"]], x = cfg$labels[[group]])
  }
  p +
    scale_y_continuous(labels = scales::percent, limits = c(0, 1)) +
    labs(y = NULL) +
    theme_minimal(base_size = 12) +
    theme(plot.title = element_text(hjust = .5),
          axis.text.x = element_text(angle = 45, hjust = 1))
}

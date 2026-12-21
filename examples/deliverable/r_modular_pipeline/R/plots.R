# Keep the same visual hierarchy on the dashboard and in the workbook.
theme_report <- function() {
  theme_minimal(base_size = 11) +
    theme(
      panel.grid.minor = element_blank(),
      panel.grid.major.x = element_blank(),
      panel.grid.major.y = element_line(colour = "#DFE6ED"),
      plot.title.position = "plot",
      plot.title = element_text(face = "bold", colour = "#1B365D"),
      plot.subtitle = element_text(colour = "#5A6772", margin = margin(b = 10)),
      axis.text = element_text(colour = "#405469"),
      axis.text.x = element_text(angle = 45, hjust = 1),
      legend.position = "bottom",
      plot.background = element_rect(fill = "white", colour = NA)
    )
}

report_plot <- function(tbl, group, cfg, overall = NULL) {
  if (group == "predictions") {
    # Each point uses the target date, one day after the scoring order.
    p <- ggplot(tbl, aes(target_day, risk, colour = shop_id)) +
      geom_point(alpha = 0.8, size = 2) +
      scale_colour_viridis_d(end = 0.85) +
      scale_x_date(date_labels = "%b %d", date_breaks = "4 days") +
      labs(title = cfg$labels[["risk"]], subtitle = "Held-out orders by target date",
           x = NULL, colour = "Shop")
  } else {
    # Highlight every joint leader. The summary adds a volume-weighted benchmark.
    subtitle <- paste("Dispatched within", cfg$dispatch_limit, "hours")
    p <- ggplot(tbl, aes(reorder(category, -on_time_rate), on_time_rate)) +
      geom_col(aes(fill = on_time_rate == max(on_time_rate)), width = 0.62) +
      scale_fill_manual(values = c("FALSE" = "#1B365D", "TRUE" = "#187C80"),
                        guide = "none")
    if (!is.null(overall)) {
      subtitle <- paste("Dashed line shows the overall rate of",
                        scales::percent(overall, accuracy = 0.1))
      p <- p + geom_hline(yintercept = overall, linetype = "dashed", colour = "#98AAB8")
    }
    p <- p +
      geom_text(aes(label = scales::percent(on_time_rate, accuracy = 0.1)),
                vjust = -0.4, size = 3.3, colour = "#1B365D", fontface = "bold") +
      labs(title = paste(cfg$labels[["on_time_rate"]], "by", group),
           subtitle = subtitle, x = NULL)
  }
  p +
    scale_y_continuous(labels = scales::percent, breaks = seq(0, 1, 0.25), limits = c(0, 1),
                       expand = expansion(mult = c(0, 0.14))) +
    labs(y = NULL) +
    theme_report()
}

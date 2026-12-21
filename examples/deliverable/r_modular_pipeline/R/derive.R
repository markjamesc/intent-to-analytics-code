derive_orders <- function(orders, cfg) {
  stopifnot(cfg$window >= 1, cfg$window <= length(unique(orders$order_day)))
  derived <- orders |>
    group_by(shop_id) |>
    arrange(order_day, .by_group = TRUE) |>
    mutate(
      on_time = dispatch_hours <= cfg$dispatch_limit,
      across(dispatch_hours,
             ~ zoo::rollapplyr(pmin(.x, cfg$dispatch_limit), cfg$window, mean, fill = NA_real_),
             .names = "recent_hours")
    ) |>
    ungroup()
  stopifnot(nrow(derived) == nrow(orders))
  derived
}

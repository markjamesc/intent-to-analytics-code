read_source <- function(path, types) {
  raw <- read_csv(path, col_types = types, name_repair = "minimal", show_col_types = FALSE)
  stop_for_problems(raw)
  cleaned <- janitor::make_clean_names(names(raw), allow_dupes = TRUE)
  stopifnot(!anyDuplicated(cleaned), identical(names(raw), names(types$cols)))
  janitor::clean_names(raw)
}

load_orders <- function(cfg) {
  shops <- read_source(cfg$shops, cols(
    shop_id = col_character(), segment = col_character(), region = col_character()
  ))
  orders <- read_source(cfg$orders, cols(
    order_id = col_character(), shop_id = col_character(), order_day = col_date("%Y-%m-%d"),
    items = col_integer(), dispatch_hours = col_double()
  )) |>
    mutate(across(c(order_id, shop_id), str_trim))

  days <- seq(cfg$dates[1], cfg$dates[2], by = "day")
  expected <- crossing(shop_id = shops$shop_id, order_day = days)
  stopifnot(
    !anyNA(shops), !anyNA(orders), !anyDuplicated(shops$shop_id), !anyDuplicated(orders$order_id),
    nrow(shops) == cfg$shop_count, nrow(orders) == nrow(expected),
    identical(range(orders$order_day), cfg$dates),
    nrow(anti_join(expected, orders, by = c("shop_id", "order_day"))) == 0,
    all(is.finite(orders$dispatch_hours)), all(orders$dispatch_hours >= 0), all(orders$items > 0)
  )
  loaded <- orders |>
    left_join(shops, by = "shop_id", relationship = "many-to-one") |>
    select(order_id, shop_id, order_day, items, dispatch_hours, segment, region)
  stopifnot(nrow(loaded) == nrow(orders), !anyNA(loaded),
            nrow(anti_join(orders, loaded, by = "order_id")) == 0)
  loaded
}

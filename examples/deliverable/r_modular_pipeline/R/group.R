expand_group <- function(derived, group) {
  derived |>
    transmute(order_id, category = .data[[group]], on_time)
}

summarize_metrics <- function(members) {
  members |>
    group_by(category) |>
    summarize(orders = n(), on_time_orders = sum(on_time),
              on_time_rate = on_time_orders / orders, .groups = "drop")
}

# Use date intervals on loaded rows, independent of the ordered rolling calculation.
assure <- function(orders, derived, members, tables, cfg) {
  checks <- tibble(check = character(), passed = logical())
  record <- function(label, ok) {
    checks <<- add_row(checks, check = label, passed = isTRUE(ok))
    if (!isTRUE(ok)) stop("Verification failed for ", label)
  }
  record("group names", identical(names(tables), cfg$groupings) &&
           identical(names(members), cfg$groupings))
  ids <- match(derived$order_id, orders$order_id)
  record("order identities", !anyNA(ids) && !anyDuplicated(ids) && length(ids) == nrow(orders))
  record("dispatch flags", identical(derived$on_time, !(orders$dispatch_hours[ids] > cfg$dispatch_limit)))
  recent <- map_dbl(ids, function(i) {
    age <- as.integer(orders$order_day[i] - orders$order_day)
    rows <- orders$shop_id == orders$shop_id[i] & age >= 0 & age < cfg$window
    if (sum(rows) < cfg$window) return(NA_real_)
    sum(pmin(orders$dispatch_hours[rows], cfg$dispatch_limit)) / cfg$window
  })
  record("rolling hours", isTRUE(all.equal(derived$recent_hours, recent, tolerance = 1e-12)))
  walk(cfg$groupings, function(group) {
    pairs <- members[[group]]
    tbl <- tables[[group]]
    record(paste(group, "membership"), !anyDuplicated(pairs$order_id) &&
             setequal(pairs$order_id, orders$order_id) &&
             identical(pairs$category[match(orders$order_id, pairs$order_id)], orders[[group]]))
    record(paste(group, "columns"),
           identical(names(tbl), c("category", "orders", "on_time_orders", "on_time_rate")))
    partitions <- split(orders$dispatch_hours, orders[[group]])
    record(paste(group, "categories"), !anyDuplicated(tbl$category) &&
             setequal(tbl$category, names(partitions)))
    hours <- partitions[tbl$category]
    counts <- lengths(hours)
    late <- map_int(hours, ~ sum(.x > cfg$dispatch_limit))
    record(paste(group, "orders"), all(tbl$orders == counts))
    record(paste(group, "on_time_orders"), all(tbl$on_time_orders == counts - late))
    record(paste(group, "on_time_rate"), all(between(tbl$on_time_rate, 0, 1)) &&
             all(abs(tbl$on_time_rate - (1 - late / counts)) <= 1e-12))
  })
  checks
}

group_orders <- function(orders, derived, cfg) {
  members <- cfg$groupings |>
    set_names() |>
    map(~ expand_group(derived, .x))
  tables <- map(members, summarize_metrics)
  print(assure(orders, derived, members, tables, cfg))
  tables
}

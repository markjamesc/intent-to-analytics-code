model_orders <- function(derived, cfg) {
  if (!requireNamespace("tidymodels", quietly = TRUE)) {
    stop("Install tidymodels to fit the optional next-order model.")
  }
  # Score at the current deadline. The next day's outcome is unavailable then.
  labeled <- derived |>
    group_by(shop_id) |>
    arrange(order_day, .by_group = TRUE) |>
    mutate(target_day = lead(order_day),
           outcome = factor(if_else(lead(on_time), "met", "late"), levels = c("late", "met"))) |>
    ungroup() |>
    filter(!is.na(target_day), !is.na(recent_hours)) |>
    arrange(order_day, shop_id)
  stopifnot(all(labeled$target_day == labeled$order_day + 1),
            all(cfg$predictors %in% c("items", "on_time", "recent_hours")))
  dates <- distinct(labeled, order_day)
  split <- rsample::initial_time_split(dates, prop = cfg$train_share)
  cutoff <- min(rsample::testing(split)$order_day)
  train <- filter(labeled, target_day < cutoff)
  test <- filter(labeled, order_day >= cutoff)
  stopifnot(max(train$target_day) < min(test$order_day),
            all(table(train$outcome) > 0), all(table(test$outcome) > 0))
  recipe <- recipes::recipe(reformulate(cfg$predictors, "outcome"), data = train)
  model <- parsnip::logistic_reg() |>
    parsnip::set_engine("glm")
  fit <- workflows::workflow() |>
    workflows::add_recipe(recipe) |>
    workflows::add_model(model) |>
    generics::fit(data = train)
  probabilities <- predict(fit, new_data = select(test, all_of(cfg$predictors)), type = "prob")
  scores <- test |>
    select(order_id, shop_id, order_day, target_day, outcome) |>
    mutate(risk = probabilities$.pred_late, baseline = mean(train$outcome == "late"))
  stopifnot(identical(scores$order_id, test$order_id), !anyDuplicated(scores$order_id),
            all(between(scores$risk, 0, 1)), identical(levels(scores$outcome), c("late", "met")))
  evaluate <- function(column) {
    p <- scores[[column]]
    positive <- scores$outcome == "late"
    n_pos <- sum(positive)
    auc <- yardstick::roc_auc(scores, outcome, all_of(column))$.estimate
    pr <- yardstick::pr_auc(scores, outcome, all_of(column))$.estimate
    rank_auc <- (sum(rank(p)[positive]) - n_pos * (n_pos + 1) / 2) / (n_pos * sum(!positive))
    curve <- yardstick::pr_curve(scores, outcome, all_of(column))
    area <- sum(abs(diff(curve$recall)) * zoo::rollmean(curve$precision, 2))
    stopifnot(abs(auc - rank_auc) < 1e-10, abs(pr - area) < 1e-10)
    tibble(method = column, roc_auc = auc, pr_auc = pr)
  }
  comparison <- map(c("risk", "baseline"), evaluate) |> list_rbind()
  saveRDS(fit, cfg$workflow)
  writeLines(capture.output(print(comparison)), cfg$model_note)
  scores
}

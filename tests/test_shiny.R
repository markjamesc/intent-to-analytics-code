source("examples/grouped_report.R")
library(shiny)

test_app <- function() {
  path <- tempfile(fileext = ".rds")
  original <- Sys.getenv("VERIFIED_RESULTS", unset = NA_character_)
  on.exit({
    unlink(path)
    if (is.na(original)) Sys.unsetenv("VERIFIED_RESULTS") else Sys.setenv(VERIFIED_RESULTS = original)
  })
  measured <- verified_results(prepare(CONFIG), CONFIG$groups)
  bundle <- list(measured = measured, verified_at = Sys.time())
  saveRDS(bundle, path)
  Sys.setenv(VERIFIED_RESULTS = path)
  app_env <- new.env()
  app <- source("examples/shiny/app.R", local = app_env)$value
  stopifnot(inherits(app, "shiny.appobj"))
  testServer(app_env$server, {
    session$setInputs(group = "entity")
    stopifnot(identical(selected(), measured$entity$summary))
    stopifnot(grepl("001", output$results), grepl("data:image/png", output$chart$src))
    session$setInputs(group = "class")
    stopifnot(identical(selected(), measured$class$summary))
    stopifnot(grepl("alpha", output$results), grepl("data:image/png", output$chart$src))
    session$setInputs(group = "unknown")
    blocked <- tryCatch({ selected(); FALSE }, shiny.silent.error = function(e) TRUE)
    stopifnot(blocked)
  })
  corrupted <- bundle
  corrupted$measured$class$summary$rate <- NULL
  saveRDS(corrupted, path)
  blocked <- tryCatch({ source("examples/shiny/app.R", local = new.env()); FALSE },
                      error = function(e) grepl("Invalid example result bundle", conditionMessage(e)))
  stopifnot(blocked)
  cat("PASS: Shiny startup, both group selections, table/chart rendering, invalid selection and malformed bundle rejection.\n")
}

test_app()

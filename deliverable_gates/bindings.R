# Parse only. Follow direct names of top-level assignments, without evaluating R.
binding <- function(x) {
  if (is.symbol(x)) return(as.character(x))
  if (is.call(x) && identical(x[[1]], as.name("::"))) return(as.character(x[[3]]))
  ""
}

emit <- function(...) {
  fields <- c(...)
  if (!any(grepl("[\t\r\n]", fields))) cat(paste(fields, collapse = "\t"), "\n", sep = "")
}

definitions <- list()
for (path in commandArgs(trailingOnly = TRUE)) {
  for (x in parse(file = path)) {
    if (is.call(x) && binding(x[[1]]) %in% c("<-", "=") && is.symbol(x[[2]])) {
      definitions[[as.character(x[[2]])]] <- x[[3]]
    }
  }
}

walk_ui <- function(x) {
  if (!is.call(x)) return(NULL)
  args <- as.list(x)[-1]
  if (length(args)) {
    named <- which(names(args) %in% c("inputId", "outputId"))
    i <- if (length(named)) named[1] else 1
    if (is.character(args[[i]])) emit("ui", args[[i]], binding(x[[1]]))
    lapply(args, walk_ui)
  }
}

inspect_output <- function(id, expr) {
  seen <- new.env(parent = emptyenv())
  visit <- function(x) {
    if (is.character(x)) emit("literal", id, x)
    if (is.symbol(x)) {
      name <- as.character(x)
      if (!nzchar(name)) return(NULL)
      emit("symbol", id, name)
      if (name %in% names(definitions) && is.null(seen[[name]])) {
        seen[[name]] <- TRUE
        visit(definitions[[name]])
      }
    }
    if (is.pairlist(x)) lapply(as.list(x), visit)
    if (is.call(x)) {
      # A field name is evidence of a metric, not a helper invocation.
      if (binding(x[[1]]) == "$") {
        visit(x[[2]])
        emit("symbol", id, as.character(x[[3]]))
      } else {
        lapply(as.list(x), visit)
      }
    }
  }
  visit(expr)
}

walk_server <- function(x) {
  if (!is.call(x)) return(NULL)
  if (binding(x[[1]]) %in% c("<-", "=")) {
    lhs <- x[[2]]
    if (is.call(lhs) && identical(lhs[[1]], as.name("$")) &&
        identical(lhs[[2]], as.name("output")) && is.call(x[[3]])) {
      id <- as.character(lhs[[3]])
      emit("server", id, binding(x[[3]][[1]]))
      inspect_output(id, x[[3]])
    }
  }
  lapply(as.list(x)[-1], walk_server)
}

invisible(walk_ui(definitions[["ui"]]))
invisible(walk_server(definitions[["server"]]))

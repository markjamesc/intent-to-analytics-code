# Compare complete named result tables against separately calculated references.
# This utility compares values; it does not construct or certify the reference.

compare_results <- function(actual, reference, contracts) {
  problems <- data.frame(table = character(), check = character(),
                         detail = character(), stringsAsFactors = FALSE)
  add_problem <- function(table, check, detail) {
    data.frame(table = table, check = check, detail = detail,
               stringsAsFactors = FALSE)
  }
  valid_names <- function(x) {
    is.list(x) && length(x) > 0L && !is.null(names(x)) &&
      !anyNA(names(x)) && all(nzchar(names(x))) && !anyDuplicated(names(x))
  }
  if (!valid_names(contracts) || !valid_names(actual) || !valid_names(reference)) {
    return(add_problem("<bundle>", "names", "All bundles require unique nonempty table names."))
  }
  for (bundle_name in c("actual", "reference")) {
    bundle <- if (bundle_name == "actual") actual else reference
    if (!setequal(names(bundle), names(contracts))) {
      problems <- rbind(problems, add_problem("<bundle>", "coverage",
        paste(bundle_name, "table names differ from the contract.")))
    }
  }

  for (table in names(contracts)) {
    if (!table %in% names(actual) || !table %in% names(reference)) next
    rule <- contracts[[table]]
    allowed <- c("keys", "values", "numeric", "abs_tol", "rel_tol", "allow_empty")
    if (!valid_names(rule) || !all(c("keys", "values") %in% names(rule)) ||
        !all(names(rule) %in% allowed)) {
      problems <- rbind(problems, add_problem(table, "contract",
        "Contract requires exact, unique supported field names, including keys and values."))
      next
    }
    # Exact lookups avoid R's partial matching of misspelled list names.
    keys <- rule[["keys"]]
    values <- rule[["values"]]
    columns <- c(keys, values)
    numeric_fields <- rule[["numeric"]]
    if (is.null(numeric_fields)) numeric_fields <- character()
    abs_tol <- if (is.null(rule[["abs_tol"]])) 0 else rule[["abs_tol"]]
    rel_tol <- if (is.null(rule[["rel_tol"]])) 0 else rule[["rel_tol"]]
    allow_empty <- if (is.null(rule[["allow_empty"]])) FALSE else rule[["allow_empty"]]
    valid_tolerance <- function(x) is.numeric(x) && length(x) == 1L &&
      !is.na(x) && is.finite(x) && x >= 0
    if (!is.character(keys) || length(keys) == 0L || !is.character(values) ||
        anyNA(columns) || any(!nzchar(columns)) || anyDuplicated(columns) ||
        !is.character(numeric_fields) || anyNA(numeric_fields) ||
        anyDuplicated(numeric_fields) || !all(numeric_fields %in% values) ||
        !valid_tolerance(abs_tol) || !valid_tolerance(rel_tol) ||
        !is.logical(allow_empty) || length(allow_empty) != 1L || is.na(allow_empty)) {
      problems <- rbind(problems, add_problem(table, "contract", "Invalid keys, coverage or tolerance."))
      next
    }
    a <- actual[[table]]
    b <- reference[[table]]
    if (!is.data.frame(a) || !is.data.frame(b) || anyDuplicated(names(a)) ||
        anyDuplicated(names(b)) || !setequal(names(a), columns) ||
        !setequal(names(b), columns)) {
      problems <- rbind(problems, add_problem(table, "columns", "Every column must be declared and present."))
      next
    }
    a <- as.data.frame(a)[columns]
    b <- as.data.frame(b)[columns]
    supported <- function(df) all(vapply(df, function(x)
      is.atomic(x) && is.null(dim(x)), logical(1)))
    if (!supported(a) || !supported(b)) {
      problems <- rbind(problems, add_problem(table, "types", "Compare atomic columns; expand list-columns explicitly."))
      next
    }
    if ((!nrow(a) || !nrow(b)) && !allow_empty) {
      problems <- rbind(problems, add_problem(table, "empty", "Empty result not authorized by the contract."))
    }
    if (anyNA(a[keys]) || anyNA(b[keys]) || anyDuplicated(a[keys]) || anyDuplicated(b[keys])) {
      problems <- rbind(problems, add_problem(table, "keys", "Keys must be nonmissing and unique."))
      next
    }
    # Two calculations can overflow identically. Agreement must not certify Inf/NaN.
    nonfinite <- function(df) any(vapply(df, function(x) {
      if (!is.numeric(x)) return(FALSE)
      any(is.infinite(x) | is.nan(x))
    }, logical(1)))
    if (nonfinite(a) || nonfinite(b)) {
      problems <- rbind(problems, add_problem(table, "nonfinite",
        "Numeric results and keys must be finite or NA; Inf and NaN are not valid results."))
      next
    }
    if (nrow(a) != nrow(b)) {
      problems <- rbind(problems, add_problem(table, "rows", "Actual and reference row counts differ."))
      next
    }
    # Sort using each named key; never concatenate keys (which can create collisions).
    a <- a[do.call(order, unname(a[keys])), , drop = FALSE]
    b <- b[do.call(order, unname(b[keys])), , drop = FALSE]
    rownames(a) <- NULL
    rownames(b) <- NULL
    if (!identical(a[keys], b[keys])) {
      problems <- rbind(problems, add_problem(table, "key_set", "Key values or types differ."))
      next
    }
    for (field in values) {
      x <- a[[field]]
      y <- b[[field]]
      if (field %in% numeric_fields) {
        same <- is.numeric(x) && is.numeric(y) &&
          identical(is.na(x), is.na(y)) && identical(is.nan(x), is.nan(y))
        if (same) {
          finite <- is.finite(x) & is.finite(y)
          exceptional <- !finite & !is.na(x) & !is.na(y)
          same <- identical(is.finite(x), is.finite(y)) &&
            all(x[exceptional] == y[exceptional]) &&
            all(abs(x[finite] - y[finite]) <= abs_tol + rel_tol * abs(y[finite]))
        }
      } else {
        same <- identical(x, y)
      }
      if (!isTRUE(same)) {
        problems <- rbind(problems, add_problem(table, "value", paste("Mismatch in", field)))
      }
    }
  }
  rownames(problems) <- NULL
  problems
}

assure_results <- function(actual, reference, contracts) {
  problems <- compare_results(actual, reference, contracts)
  if (nrow(problems)) {
    print(problems, row.names = FALSE)
    stop("Analytical verification failed; publication blocked.", call. = FALSE)
  }
  invisible(actual)
}

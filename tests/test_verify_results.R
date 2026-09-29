source("R/verify_results.R")

checks <- 0L
check <- function(condition, name) {
  if (!isTRUE(condition)) stop(paste("FAILED:", name), call. = FALSE)
  checks <<- checks + 1L
  cat("PASS:", name, "\n")
}

expected <- list(summary = data.frame(
  group = c("alpha", "beta"), n = c(2L, 1L), rate = c(0.15, NA_real_),
  state = c("keep", "review"), stringsAsFactors = FALSE
))
contract <- list(summary = list(
  keys = "group", values = c("n", "rate", "state"), numeric = "rate",
  abs_tol = 1e-12, rel_tol = 1e-12
))
passes <- function(actual = expected, reference = expected, rules = contract) {
  nrow(compare_results(actual, reference, rules)) == 0L
}

check(passes(), "valid complete result")
x <- expected; x$summary <- x$summary[2:1, ]
check(passes(x), "row order ignored using keys")
x <- expected; x$summary$n[1] <- 3L
check(!passes(x), "wrong count rejected")
x <- expected; x$summary$rate[1] <- 0.20
check(!passes(x), "wrong rate rejected")
x <- expected; x$summary$rate[2] <- 0
check(!passes(x), "NA to zero rejected")
x <- expected; x$summary$rate[2] <- NaN
check(!passes(x), "NA to NaN rejected")
x <- expected; x$summary$rate[1] <- x$summary$rate[1] + 1e-14
check(passes(x), "declared floating tolerance accepted")
x <- expected; x$summary$state[1] <- "review"
check(!passes(x), "categorical decision exact")
x <- expected; x$summary$group <- rev(x$summary$group)
check(!passes(x), "wrong group assignment rejected despite same totals")
x <- expected; x$summary <- x$summary[1, ]
check(!passes(x), "missing group rejected")
x <- expected; x$summary <- rbind(x$summary, x$summary[1, ])
check(!passes(x), "duplicate key rejected")
x <- expected; x$summary$group[1] <- NA_character_
check(!passes(x), "missing key rejected")
x <- expected; x$summary$unverified <- 1
check(!passes(x), "extra unverified column rejected")
x <- expected; x$summary$rate <- NULL
check(!passes(x), "missing calculated column rejected")
x <- expected; x$extra <- x$summary
check(!passes(x), "extra table rejected")
x <- expected; names(x) <- "other"
check(!passes(x), "wrong table rejected")
check(!passes(reference = list()), "missing reference rejected")
x <- expected; x$summary$n <- as.character(x$summary$n)
check(!passes(x), "exact-field type change rejected")
x <- expected; x$summary$rate[1] <- Inf
check(!passes(x), "finite to infinite rejected")
check(!passes(x, x), "matching infinity rejected even when both calculations overflow")
y <- x; y$summary$rate[1] <- -Inf
check(!passes(y, x), "infinity sign mismatch rejected")
r <- contract; r$summary$numeric <- "unknown"
check(!passes(rules = r), "invalid numeric contract rejected")
r <- contract; r$summary$abs_tol <- -1
check(!passes(rules = r), "negative tolerance rejected")
r <- contract; r$summary$abs_tol <- Inf
check(!passes(rules = r), "infinite tolerance rejected")
r <- contract; r$summary <- "bad"
check(!passes(rules = r), "malformed table contract rejected")
r <- contract; names(r$summary)[names(r$summary) == "abs_tol"] <- "abs_tolerance"
check(!passes(rules = r), "partial-match tolerance spelling rejected")
r <- contract; names(r$summary)[names(r$summary) == "keys"] <- "keys_typo"
check(!passes(rules = r), "partial-match key spelling rejected")
r <- contract; r$summary <- c(r$summary, list(abs_tol = 100))
check(!passes(rules = r), "duplicate contract fields rejected")
r <- contract; r$summary$allow_empty <- "TRUE"
check(!passes(rules = r), "nonlogical empty-output permission rejected")
x <- expected; x$summary$rate[2] <- NaN
check(!passes(x, x), "matching NaN rejected")
x <- expected; x$summary$n <- c(Inf, 1)
check(!passes(x, x), "infinity in exact fields rejected")
x <- expected; x$summary <- x$summary[FALSE, ]
check(!passes(x, x), "empty result rejected by default")
r <- contract; r$summary$allow_empty <- TRUE
check(passes(x, x, r), "explicitly expected empty result accepted")
x <- expected; x$summary$rate <- I(list(0.15, NA_real_))
check(!passes(x), "nested value columns require explicit expansion")

members <- list(membership = data.frame(
  source_id = c("1", "1", "2"), group = c("a", "b", "b")
))
member_contract <- list(membership = list(keys = c("source_id", "group"), values = character()))
check(nrow(compare_results(members, members, member_contract)) == 0, "overlapping memberships accepted")
x <- members; x$membership$group[3] <- "a"
check(nrow(compare_results(x, members, member_contract)) > 0, "changed membership rejected")

published <- FALSE
x <- expected; x$summary$n[1] <- 999L
tryCatch({
  assure_results(x, expected, contract)
  published <- TRUE
}, error = function(e) NULL)
check(!published, "failed assurance blocks downstream publication")

cat(checks, "comparator tests passed.\n")

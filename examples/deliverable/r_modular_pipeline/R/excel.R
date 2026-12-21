# Keep ties visible in both the takeaway and the summary table.
rate_extremes <- function(tbl) {
  label <- function(rate) {
    categories <- tbl$category[tbl$on_time_rate == rate]
    paste(paste(categories, collapse = ", "), scales::percent(rate, accuracy = 0.1))
  }
  c(best = label(max(tbl$on_time_rate)), worst = label(min(tbl$on_time_rate)))
}

# The two bookend sheets are workbook views only. Keep the app's tables unchanged.
report_pages <- function(tables, values, cfg) {
  window <- paste(cfg$dates, collapse = " to ")
  scope <- paste(window, "|", values$shops, "fictional shops")
  extremes <- rate_extremes(tables$segment)
  summary <- tibble(
    Metric = c("Total orders", "On-time orders", "Overall on-time rate",
               "Best segment", "Worst segment", "Order dates"),
    Value = c(NA_character_, NA_character_, NA_character_, extremes, window)
  )
  headline <- paste(scales::percent(values$overall, accuracy = 0.1), "of orders shipped within",
                    cfg$dispatch_limit, "hours of placement.")
  front <- list(tbl = summary, title = "Summary", scope = scope, takeaway = headline,
                widths = c(27, 33), plot = report_plot(tables$segment, "segment", cfg, values$overall))

  details <- imap(tables, function(tbl, group) {
    if (group == "predictions") {
      dates <- paste(range(tbl$target_day), collapse = " to ")
      scope <- paste(dates, "| Held-out target dates for", values$shops, "fictional shops")
      risks <- scales::percent(range(tbl$risk), accuracy = 0.1)
      takeaway <- paste("Predicted late dispatch risk ranges from", risks[1], "to", risks[2])
      title <- "Next Order Predictions"
    } else {
      rates <- rate_extremes(tbl)
      takeaway <- paste("Highest on-time rate:", rates["best"], "  |  Lowest:", rates["worst"])
      title <- paste("By", str_to_title(group))
    }
    # Leave room for the filter arrow as well as the longest displayed value.
    widths <- imap_dbl(tbl, function(column, name) {
      max(15, nchar(name) + 7, nchar(as.character(column)) + 3)
    })
    list(tbl = tbl, title = title, scope = scope, takeaway = takeaway,
         widths = widths, plot = report_plot(tbl, group, cfg))
  })

  metadata <- tibble(
    Field = c("Run time", "Order dates", "Orders source", "Shops source", "Orders",
              "On-time orders", "On-time rate", "Segment and region"),
    Detail = c(format(Sys.time(), "%Y-%m-%d %H:%M:%S UTC", tz = "UTC"), window,
               paste(values$total, "rows"), paste(values$shops, "rows"),
               "Every order placed in the date window, including both endpoints.",
               paste("Orders dispatched within", cfg$dispatch_limit, "hours, including the deadline."),
               "On-time orders divided by all orders in the same group.",
               "Each order appears once in each view. Adding the views counts it twice.")
  )
  if ("predictions" %in% names(tables)) {
    metadata <- bind_rows(metadata, tibble(
      Field = c("Risk", "Baseline", "Outcome"),
      Detail = c("Estimated probability that the shop's next order will dispatch late.",
                 "Share of late next orders in the training data.",
                 "Whether the next order met its deadline or was late.")
    ))
  }
  back <- list(tbl = metadata, title = "Metadata", scope = scope, widths = c(27, 90),
               takeaway = paste(values$on_time, "of", values$total, "orders met the deadline."))
  c(list(Summary = front), details, list(Metadata = back))
}

write_sheet <- function(wb, page, sheet, values, cfg) {
  tbl <- page$tbl
  cols <- seq_along(tbl)
  rows <- seq_len(nrow(tbl)) + 5
  addWorksheet(wb, sheet)
  showGridLines(wb, sheet, showGridLines = FALSE)
  pageSetup(wb, sheet, orientation = "landscape", fitToWidth = TRUE, fitToHeight = TRUE,
            paperSize = if (sheet == "predictions") 3 else 9,
            left = 0.4, right = 0.4, top = 0.5, bottom = 0.5)
  freezePane(wb, sheet, firstActiveRow = 6, firstActiveCol = 2)
  setColWidths(wb, sheet, cols, page$widths)
  setRowHeights(wb, sheet, 1:5, c(32, 19, 21, 10, 25))

  # Merge only the heading rows so filters and table keys remain independent.
  lines <- c(paste(cfg$report_title, page$title, sep = " - "), page$scope, page$takeaway)
  styles <- list(
    createStyle(fontSize = 15, fontColour = "#1B365D", textDecoration = "bold"),
    createStyle(fontSize = 10, fontColour = "#5A6772"),
    createStyle(fontSize = 10, fontColour = "#245E68", textDecoration = "italic")
  )
  iwalk(styles, function(style, row) {
    mergeCells(wb, sheet, cols = cols, rows = row)
    writeData(wb, sheet, lines[row], startRow = row)
    addStyle(wb, sheet, style, rows = row, cols = 1)
  })

  header <- createStyle(fgFill = "#1B365D", fontColour = "#FFFFFF", textDecoration = "bold",
                        valign = "center", halign = "left", indent = 1)
  writeDataTable(wb, sheet, tbl, startRow = 5, startCol = 1, tableName = paste0("dispatch_", sheet),
                 tableStyle = "TableStyleMedium2", headerStyle = header, withFilter = TRUE)
  setRowHeights(wb, sheet, rows, if (sheet == "Summary") 34 else if (sheet == "predictions") 15 else 24)

  # Apply formats by field name so numeric values remain useful in Excel.
  formats <- c(orders = "#,##0", on_time_orders = "#,##0", order_day = "yyyy-mm-dd",
               target_day = "yyyy-mm-dd", set_names(rep("0.0%", length(cfg$rate_columns)), cfg$rate_columns))
  walk(cols, function(col) {
    name <- names(tbl)[col]
    numeric_field <- name %in% names(formats)
    style <- createStyle(fontColour = "#344B60", valign = "center", indent = 1,
                         halign = if (numeric_field) "right" else "left",
                         numFmt = if (numeric_field) formats[[name]] else "GENERAL")
    addStyle(wb, sheet, style, rows, col, gridExpand = TRUE)
  })

  # A mixed KPI column needs individual numeric cells alongside the text labels.
  if (sheet == "Summary") {
    iwalk(list(values$total, values$on_time, values$overall), function(value, i) {
      writeData(wb, sheet, value, startRow = 5 + i, startCol = 2)
      style <- createStyle(fontSize = 14, textDecoration = "bold", fontColour = "#12666A",
                           numFmt = if (i == 3) "0.0%" else "#,##0",
                           halign = "right", valign = "center", indent = 1)
      addStyle(wb, sheet, style, 5 + i, 2)
    })
  }
  if (!is.null(page$plot)) {
    setColWidths(wb, sheet, ncol(tbl) + 1, 3)
    print(page$plot)
    size <- if (sheet == "predictions") 2 else 1
    insertPlot(wb, sheet, width = 6 * size, height = 4 * size,
               startCol = ncol(tbl) + 2, startRow = 5, fileType = "png", dpi = 300)
  }
}

write_report <- function(tables, values, cfg) {
  pages <- report_pages(tables, values, cfg)
  stopifnot(capabilities("png"), !anyDuplicated(tolower(names(pages))),
            all(grepl("^[A-Za-z_]{1,31}$", names(pages))))
  # A headless device needs a display list for insertPlot's device copy.
  pdf(NULL, width = 6, height = 4)
  on.exit(dev.off(), add = TRUE)
  dev.control(displaylist = "enable")
  wb <- createWorkbook(creator = "Dispatch report")
  iwalk(pages, function(page, sheet) write_sheet(wb, page, sheet, values, cfg))
  # openxlsx can leave a drawing link on a sheet with no image. Remove only
  # that unused link so other workbook readers can open the metadata table.
  index <- match("Metadata", names(pages))
  links <- wb$worksheets_rels[[index]]
  wb$worksheets_rels[[index]] <- links[!grepl('/relationships/drawing"', links, fixed = TRUE)]
  saveWorkbook(wb, cfg$workbook, overwrite = TRUE)

  # Read from the table header, skipping the three display lines and spacer.
  stopifnot(identical(getSheetNames(cfg$workbook), names(pages)))
  iwalk(pages, function(page, sheet) {
    saved <- read.xlsx(cfg$workbook, sheet = sheet, startRow = 5, detectDates = TRUE)
    expected <- page$tbl |> mutate(across(where(is.factor), as.character))
    if (sheet == "Summary") {
      kpis <- c(values$total, values$on_time, values$overall)
      stopifnot(isTRUE(all.equal(as.numeric(saved$Value[1:3]), kpis, tolerance = 1e-10)))
      saved$Value[1:3] <- NA_character_
    }
    stopifnot(identical(names(saved), names(expected)),
              isTRUE(all.equal(saved, as.data.frame(expected), tolerance = 1e-10,
                               check.attributes = FALSE)))
  })
}

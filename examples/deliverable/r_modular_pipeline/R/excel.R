write_sheet <- function(wb, tbl, group, cfg) {
  addWorksheet(wb, group)
  freezePane(wb, group, firstActiveRow = 2, firstActiveCol = 2)
  writeData(wb, group, tbl)
  setColWidths(wb, group, cols = seq_along(tbl), widths = "auto")
  addStyle(wb, group, createStyle(numFmt = "PERCENTAGE"),
           rows = seq_len(nrow(tbl)) + 1, cols = which(names(tbl) %in% cfg$rate_columns),
           gridExpand = TRUE)
  p <- report_plot(tbl, group, cfg)
  print(p)
  insertPlot(wb, group, startCol = ncol(tbl) + 3, startRow = 2, fileType = "png", dpi = 300)
}

write_report <- function(tables, cfg) {
  stopifnot(capabilities("png"), !anyDuplicated(tolower(names(tables))),
            all(grepl("^[a-z_]{1,31}$", names(tables))))
  # A headless device needs a display list for insertPlot's device copy.
  pdf(NULL, width = 6, height = 4)
  on.exit(dev.off(), add = TRUE)
  dev.control(displaylist = "enable")
  wb <- createWorkbook()
  iwalk(tables, ~ write_sheet(wb, .x, .y, cfg))
  saveWorkbook(wb, cfg$workbook, overwrite = TRUE)
  stopifnot(identical(getSheetNames(cfg$workbook), names(tables)))
  iwalk(tables, function(tbl, group) {
    saved <- read.xlsx(cfg$workbook, sheet = group, detectDates = TRUE)
    expected <- tbl |> mutate(across(where(is.factor), as.character))
    stopifnot(identical(names(saved), names(tbl)),
              isTRUE(all.equal(saved, as.data.frame(expected), tolerance = 1e-10,
                               check.attributes = FALSE)))
  })
}

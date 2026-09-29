library(shiny)
library(ggplot2)

# Set VERIFIED_RESULTS to one specific verified bundle, or use today's demo output.
bundle_path <- Sys.getenv("VERIFIED_RESULTS", unset = file.path(
  "..", "..", "results", format(Sys.Date(), "%Y-%m-%d"), "verified_results.rds"
))
if (!file.exists(bundle_path)) stop("Run examples/grouped_report.R first, or set VERIFIED_RESULTS.")
bundle <- readRDS(bundle_path)
valid_summary <- function(metrics) {
  df <- metrics[["summary"]]
  columns <- c("group_value", "n_obs", "events", "exposure", "rate")
  if (!is.data.frame(df) || !identical(names(df), columns) || !nrow(df)) return(FALSE)
  if (!is.character(df$group_value) || anyNA(df$group_value) || anyDuplicated(df$group_value)) return(FALSE)
  all(vapply(df[setdiff(columns, "group_value")], function(x) {
    is.numeric(x) && !any(is.infinite(x) | is.nan(x))
  }, logical(1)))
}
if (!is.list(bundle) || !is.list(bundle[["measured"]]) || !length(bundle[["measured"]]) ||
    is.null(names(bundle[["measured"]])) || anyNA(names(bundle[["measured"]])) ||
    any(!nzchar(names(bundle[["measured"]]))) || anyDuplicated(names(bundle[["measured"]])) ||
    !inherits(bundle[["verified_at"]], "POSIXct") || length(bundle[["verified_at"]]) != 1L ||
    is.na(bundle[["verified_at"]]) || !all(vapply(bundle[["measured"]], function(metrics) {
      is.list(metrics) && valid_summary(metrics)
    }, logical(1)))) stop("Invalid example result bundle.")

ui <- fluidPage(
  titlePanel("Grouped analysis — fictional example"),
  sidebarLayout(
    sidebarPanel(
      selectInput("group", "Grouping", choices = names(bundle$measured)),
      helpText(paste("Verified dataset saved:", bundle$verified_at)),
      helpText("NA means the rate could not be calculated; it is not zero.")
    ),
    mainPanel(plotOutput("chart"), tableOutput("results"))
  )
)

server <- function(input, output, session) {
  selected <- reactive({
    req(input$group %in% names(bundle$measured))
    bundle$measured[[input$group]]$summary
  })
  output$results <- renderTable(selected(), digits = 4)
  output$chart <- renderPlot({
    ggplot(selected(), aes(group_value, rate)) +
      geom_col(na.rm = TRUE, fill = "#287D8E") +
      labs(x = input$group, y = "Events / exposure") + theme_minimal()
  })
}

shinyApp(ui, server)

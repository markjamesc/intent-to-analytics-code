library(shiny)
library(bslib)
library(ggplot2)

source("../config.R", local = TRUE)
source("../R/plots.R", local = TRUE)
tables <- readRDS(cfg$tables)
choices <- setNames(names(tables), cfg$labels[names(tables)])
ui <- page_sidebar(
  title = "Fictional order dispatch",
  sidebar = sidebar(selectInput("group", "View", choices)),
  card(plotOutput("dispatch")),
  card(tableOutput("details"))
)
server <- function(input, output, session) {
  selected <- reactive(tables[[req(input$group)]])
  output$dispatch <- renderPlot(report_plot(selected(), input$group, cfg))
  output$details <- renderTable({
    rows <- selected()
    dates <- vapply(rows, inherits, logical(1), "Date")
    rows[dates] <- lapply(rows[dates], format, format = "%Y-%m-%d")
    rows
  }, digits = 4)
}
shinyApp(ui, server)

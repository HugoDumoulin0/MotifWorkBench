# Evaluate the real Shiny reactives against the analysis' token counts.
arguments <- commandArgs(trailingOnly = TRUE)
script <- normalizePath(arguments[1], mustWork = TRUE)
manifest <- normalizePath(arguments[2], mustWork = TRUE)
root <- normalizePath(arguments[3], mustWork = TRUE)
scope <- new.env(parent = globalenv())
scope$commandArgs <- function(trailingOnly = FALSE) c(manifest, "127.0.0.1", "0", root)
for (expression in parse(script)) {
  if (is.call(expression) && identical(expression[[1]], quote(shiny::runApp))) next
  eval(expression, envir = scope)
}
mapping <- jsonlite::fromJSON(manifest)
chosen <- names(mapping)[grepl("^id_.*motifs_", names(mapping))][1]
stopifnot(!is.na(chosen))
raw <- read.delim(file.path(root, mapping[[chosen]]), row.names = 1, check.names = FALSE)
sizes <- unlist(jsonlite::fromJSON(file.path(root, "Patterns_results", "text_sizes.json"))$texts)
shiny::testServer(scope$server, {
  session$setInputs(input_sel_method = TRUE, dataset_select = chosen, analysis_method = "PCA")
  session$flushReact()
  expected <- sweep(t(as.matrix(raw)), 1, as.numeric(sizes[colnames(raw)]), "/")
  actual <- as.matrix(data_PCA())
  stopifnot(isTRUE(all.equal(unname(actual), unname(expected))))
  stopifnot(all(is.finite(res_pca()$eig)))
  session$setInputs(analysis_method = "CA")
  session$flushReact()
  stopifnot(isTRUE(all.equal(unname(as.matrix(data_CA())), unname(as.matrix(raw)))))
})
cat("ACP: normalisation par taille des textes et calcul factoriel OK; AFC OK\n")

PY ?= python

.PHONY: all analysis opportunity test extracts

all: analysis opportunity test

extracts:
	$(PY) scripts/00_prepare_extracts.py --cbs $(CBS) --rivm $(RIVM)

analysis:
	$(PY) scripts/01_run_analysis.py

# Two-neighborhood planting study
opportunity:
	$(PY) scripts/04_planting_opportunities.py

test:
	$(PY) -m pytest

.PHONY: run test validate docs

run:
	python serve.py

test:
	python -m unittest discover -s tests -v

validate:
	python tools/validate_project.py

docs:
	python tools/create_figures.py

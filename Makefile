
# Quick sanity check to run before each commmit
check:
	tox -e black -e flake8

# Reformat the code and show changes made by black
black:
	black --line-length 80 --skip-string-normalization --diff --quiet debusine/
	black --line-length 80 --skip-string-normalization debusine/

coverage:
	python3 -m coverage erase
	python3 -m coverage run -p ./manage.py test debusine.db debusine.server debusine.web
	python3 -m coverage run -p -m unittest discover debusine.client
	python3 -m coverage run -p -m unittest discover debusine.tasks
	python3 -m coverage run -p -m unittest discover debusine.test
	python3 -m coverage run -p -m unittest discover debusine.worker
	python3 -m coverage combine
	python3 -m coverage html

.PHONY: check black coverage

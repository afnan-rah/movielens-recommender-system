.PHONY: build smoke team-copies

build:
	python3 scripts/build_sqlite.py --force

smoke:
	python3 scripts/build_sqlite.py --base-name smoke.db --limit-ratings 50000 --limit-tags 10000 --force

team-copies:
	python3 scripts/build_sqlite.py --copy-only --team-size 5 --force

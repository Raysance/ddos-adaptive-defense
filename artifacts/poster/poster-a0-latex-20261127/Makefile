.PHONY: all clean
all:
	mkdir -p .build
	xelatex -interaction=nonstopmode -halt-on-error -output-directory=.build main.tex
	xelatex -interaction=nonstopmode -halt-on-error -output-directory=.build main.tex
	cp .build/main.pdf poster.pdf
clean:
	rm -rf .build

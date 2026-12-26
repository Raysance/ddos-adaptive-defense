LATEX := xelatex -interaction=nonstopmode -halt-on-error -output-directory=.build
.PHONY: all clean figures
all: figures
	$(LATEX) main.tex
	$(LATEX) main.tex
	cp .build/main.pdf poster.pdf

figures:
	mkdir -p .build
	$(LATEX) figures/pipeline.tex
	$(LATEX) figures/flows.tex
	cp .build/pipeline.pdf .build/flows.pdf figures/

clean:
	rm -rf .build

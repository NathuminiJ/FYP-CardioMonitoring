"""Research figures: Phase 2 (dataset, cohort and raw signals) and Phase 3 (preprocessing and features).

Every figure is built from pipeline outputs, re-verifies the statistics it displays against the stored reports and is
saved as a 300-dpi PNG plus an SVG with a manifest that records its sources (with checksums) and caption.
"""

from ml_engine.pipeline.figures.runner import FIGURES, PHASES, run_figures

__all__ = ["FIGURES", "PHASES", "run_figures"]

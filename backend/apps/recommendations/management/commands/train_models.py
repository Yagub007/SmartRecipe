"""python manage.py train_models [--quick] [--seed 42] [--users N] [--augmented N] [--foodcom-users N] [--no-foodcom]

Trains the query classifier and the learning-to-rank model, evaluates both against their baselines
(rule-based parser; deterministic score, random and popularity on real users) and writes:

* the versioned model bundle      ml_artifacts/smartrecipe_ml_v2.joblib
* the metrics report              ml_artifacts/smartrecipe_ml_v2.metrics.json
* the generated datasets          apps/recommendations/ml/data/generated/

Full mode (default, a few minutes): 6 000 augmented queries, 5-fold CV grid search for the classifier,
400 simulated users + up to 6 000 real Food.com users (if ml_data/foodcom/ has the Kaggle files),
grouped 4-fold CV grid search for the ranker. ``--quick``: fixed hyper-parameters, seconds.
"""
from pathlib import Path

from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Train SmartRecipe's own ML models (query classifier + learning-to-rank) and report metrics."

    def add_arguments(self, parser):
        parser.add_argument("--quick", action="store_true", help="no hyper-parameter search, small data (seconds)")
        parser.add_argument("--seed", type=int, default=42)
        parser.add_argument("--users", type=int, default=None, help="simulated users (default 400; quick 200)")
        parser.add_argument("--sessions", type=int, default=4, help="sessions per simulated user")
        parser.add_argument("--augmented", type=int, default=None, help="augmented queries (default 6000; quick 2400)")
        parser.add_argument("--foodcom-users", type=int, default=None, help="real Food.com users (default 6000; quick 1500)")
        parser.add_argument("--no-foodcom", action="store_true", help="ignore the Food.com files even if present")
        parser.add_argument("--jobs", type=int, default=-1, help="parallel CPU workers for the searches (-1 = all)")
        parser.add_argument("--output", type=str, default=None, help="model file (default: settings.ML['MODEL_PATH'])")
        parser.add_argument("--no-datasets", action="store_true", help="do not write the generated datasets")

    def handle(self, *args, **opts):
        from apps.catalog.models import Recipe
        from apps.recommendations.ml.training import train_all

        if not Recipe.objects.filter(is_verified=True, owner__isnull=True).exists():
            self.stderr.write("The catalog is empty. Run `python manage.py seed_data` first.")
            return
        _, m = train_all(seed=opts["seed"], n_augmented=opts["augmented"], n_users=opts["users"],
                         sessions_per_user=opts["sessions"], output=Path(opts["output"]) if opts["output"] else None,
                         write_datasets=not opts["no_datasets"], log=self.stdout.write, quick=opts["quick"],
                         use_foodcom=not opts["no_foodcom"], foodcom_users=opts["foodcom_users"], n_jobs=opts["jobs"])
        self._report(m)

    def _row(self, name, res):
        return (f"   {name:<14} NDCG@3={res['ndcg@3']:.3f} NDCG@5={res['ndcg@5']:.3f} "
                f"P@3={res['precision@3']:.3f} P@5={res['precision@5']:.3f} MRR={res['mrr']:.3f} (n={res['queries']})")

    def _report(self, m):
        w = self.stdout.write
        w("\n== Query classifier (hand-written test set) ==")
        hw = m["intent"]["test_handwritten"]
        w(f"{'group':<12}{'rules F1':>10}{'ML F1':>10}{'rules+ML F1':>14}   (micro)")
        for g in ("categories", "diets", "prefs"):
            w(f"{g:<12}{hw['rules'][g]['micro_f1']:>10.3f}{hw['ml'][g]['micro_f1']:>10.3f}{hw['rules+ml'][g]['micro_f1']:>14.3f}")
        w(f"{'time acc':<12}{hw['rules']['time_accuracy']:>10.3f}{hw['ml']['time_accuracy']:>10.3f}")
        w(f"{'servings acc':<12}{hw['rules']['servings_accuracy']:>10.3f}{hw['ml']['servings_accuracy']:>10.3f}")
        w("\n== Learning to rank: held-out simulated users ==")
        t = m["ranker"]["test"]
        for subset in ("all", "with_history", "cold_start", "production_top8"):
            if subset in t:
                w(f"-- {subset}")
                for name, res in t[subset].items():
                    w(self._row(name, res))
        real = m["ranker"].get("real")
        if real:
            w(f"\n== Learning to rank: held-out REAL Food.com users ({real['test_users']} users) ==")
            for name, res in real["test"]["all"].items():
                w(self._row(name, res))
        w(f"\nStages (s): {m['stages_seconds']}")
        self.stdout.write(self.style.SUCCESS(f"Model {m['model_id']} ({m['mode']}) trained in {m['training_seconds']} s"))

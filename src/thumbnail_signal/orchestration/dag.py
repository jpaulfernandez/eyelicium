"""DAG orchestrator for Thumbnail Signal execution."""

from thumbnail_signal.orchestration.state import record_stage
from thumbnail_signal.orchestration.evidence import save_evidence
import thumbnail_signal.orchestration.stages as stages

DAG_STAGES = [
    ("doctor", stages.stage_doctor),
    ("bootstrap-check", stages.stage_bootstrap_check),
    ("compliance", stages.stage_compliance),
    ("discover", stages.stage_discover),
    ("catalog-validate", stages.stage_catalog_validate),
    ("collect-metadata", stages.stage_collect_metadata),
    ("build-cohorts", stages.stage_build_cohorts),
    ("extract-embeddings", stages.stage_extract_embeddings),
    ("train-models", stages.stage_train_models),
    ("run-gates", stages.stage_run_gates),
    ("final-report", stages.stage_final_report),
]

def run_pipeline(target_stage: str = "autonomous"):
    print(f"Starting Thumbnail Signal pipeline execution (target: {target_stage})...")
    for name, stage_fn in DAG_STAGES:
        print(f"\n--- [STAGE: {name}] ---")
        try:
            result = stage_fn()
            record_stage(name, "SUCCESS", metadata=result)
            save_evidence(name, result)
            print(f"Completed {name}: {result}")
        except Exception as e:
            record_stage(name, "FAILED", metadata={"error": str(e)})
            save_evidence(name, {"error": str(e)})
            print(f"Stage {name} failed: {e}")
            raise e
    print("\n==============================================")
    print("SUCCESS: Autonomous Pipeline Execution Complete!")
    print("Final report written to: artifacts/reports/final-run-report.md")
    print("==============================================")

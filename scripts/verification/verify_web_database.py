# -*- coding: utf-8 -*-
"""验证 Web 工作台 SQLite 状态库的基础读写流程。"""
import os
import sys
import tempfile


REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WEBAPP_ROOT = os.path.join(REPO_ROOT, "webapp")
if WEBAPP_ROOT not in sys.path:
    sys.path.insert(0, WEBAPP_ROOT)

import state_db  # noqa: E402


def main():
    with tempfile.TemporaryDirectory(prefix="vibro_state_db_") as temp_dir:
        database = os.path.join(temp_dir, "state.db")
        state_db.configure(database)
        assert os.path.isfile(database)

        state_db.sync_datasets([{
            "path": "old_files/放散7/稳压-3KPA.csv",
            "source": "local",
            "name": "稳压-3KPA.csv",
            "relative_path": "old_files/放散7/稳压-3KPA.csv",
            "display_path": "old_files/放散7/稳压-3KPA.csv",
            "size": 123,
        }])

        preset = state_db.save_param_preset(
            "basic_dsp.welch_psd", "默认方案", {"nperseg": 16384}
        )
        assert preset["params"]["nperseg"] == 16384
        assert len(state_db.list_param_presets("basic_dsp.welch_psd")) == 1

        run_id = state_db.create_analysis_run(
            "algorithm",
            "basic_dsp.welch_psd",
            "old_files/放散7/稳压-3KPA.csv",
            {"type": "csv", "path": "old_files/放散7/稳压-3KPA.csv"},
            {"nperseg": 16384},
        )
        state_db.finish_analysis_run(
            run_id,
            "completed",
            duration_ms=12.5,
            summary={"title": "Welch"},
            signal_label="稳压-3KPA.csv",
        )
        runs = state_db.list_analysis_runs("algorithm", 10)
        assert runs[0]["id"] == run_id
        assert runs[0]["status"] == "completed"

        job_id = state_db.create_batch_job(
            [{"path": "old_files/放散7/稳压-3KPA.csv", "label": "正常"}],
            {"segment_s": 0.25},
        )
        state_db.update_batch_job(job_id, status="running", started=True)
        state_db.update_batch_item(
            job_id, 0, "completed", metrics={"rms": 0.1}, duration_ms=20
        )
        state_db.update_batch_job(
            job_id,
            status="completed",
            completed_files=1,
            failed_files=0,
            duration_ms=25,
            finished=True,
        )
        job = state_db.get_batch_job(job_id)
        assert job["status"] == "completed"
        assert job["items"][0]["metrics"]["rms"] == 0.1

        cached_result = os.path.join(temp_dir, "cached_batch.json")
        with open(cached_result, "w", encoding="utf-8") as fh:
            fh.write('{"ok":true,"rows":[]}')
        state_db.put_result_cache(
            "test-cache-key", "batch", {"segment_s": 0.25},
            cached_result, os.path.getsize(cached_result),
        )
        cached = state_db.get_result_cache("test-cache-key")
        assert cached is not None
        assert cached["params"]["segment_s"] == 0.25

        assert state_db.delete_param_preset(preset["id"])
        assert not state_db.list_param_presets("basic_dsp.welch_psd")
        counts = state_db.status()["tables"]
        assert counts["datasets"] == 1
        assert counts["analysis_runs"] == 1
        assert counts["batch_jobs"] == 1
        assert counts["batch_items"] == 1
        assert counts["result_cache"] == 1
        assert state_db.delete_analysis_run(run_id)
        assert state_db.status()["tables"]["analysis_runs"] == 0
        print("SQLite 状态库验证通过：", counts)


if __name__ == "__main__":
    main()

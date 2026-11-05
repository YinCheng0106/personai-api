"""Offline-only tests. Run with unittest, without API tests/conftest or app startup."""

from __future__ import annotations

import contextlib
import copy
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import demo_dataset as demo


class DemoDatasetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = demo.generate()

    def mapping(self):
        # TEST-ONLY UUIDs; no account is registered or represented as existing.
        return {
            "dataset_version": demo.VERSION,
            "accounts": {
                key: {**value, "user_id": uid, "jwt_subject": uid}
                for (key, value), uid in zip(
                    demo.ACCOUNTS.items(), (str(uuid4()), str(uuid4())), strict=True
                )
            },
        }

    def inventory(self, mapping, rows):
        return {
            "dataset_version": demo.VERSION,
            "fixture_sha256": demo.digest(self.data),
            "binding_sha256": demo.digest(mapping),
            "rows": rows,
        }

    def invoke(self, *args):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = demo.main(list(args))
        return code, stdout.getvalue(), stderr.getvalue()

    def test_determinism_and_checked_in_integrity(self):
        self.assertEqual(demo.encoded(self.data), demo.encoded(demo.generate()))
        self.assertEqual(demo.load_package(), self.data)
        manifest = demo.read_json(demo.DEFAULT_ARTIFACTS / "manifest.json")
        self.assertEqual(manifest["fixture_sha256"], demo.digest(self.data))
        self.assertEqual(manifest["row_count"], 104)

    def test_schema_and_enums_match_actual_application(self):
        from personai_api.services.inbody import ExerciseIntensity, ExerciseType

        demo.validate_dataset(self.data)
        self.assertEqual({e.value for e in ExerciseType}, {"squat", "pushup"})
        self.assertEqual(
            {e.value for e in ExerciseIntensity}, {"light", "moderate", "vigorous"}
        )
        for item in self.data["rows"]:
            self.assertNotIn("user_id", item["values"])
            self.assertNotIn("form_score", item["values"])

    def test_eight_weeks_rest_days_and_account_separation(self):
        stats = demo.statistics(self.data)
        for owner, counts in (("primary", (64, 8, 1, 1)), ("secondary", (24, 4, 1, 1))):
            self.assertEqual(tuple(stats[owner]["rows_by_table"].values()), counts)
        self.assertEqual(stats["primary"]["training_days"], 32)
        self.assertEqual(stats["secondary"]["training_days"], 12)
        self.assertEqual(
            [w["training_days"] for w in stats["primary"]["weekly"]], [4] * 8
        )
        self.assertEqual(stats["primary"]["inbody_history_snapshots"], 4)
        mapping = self.mapping()
        rows = demo.materialize(self.data, mapping)
        for item, materialized in zip(self.data["rows"], rows, strict=True):
            self.assertEqual(
                materialized["row"]["user_id"],
                mapping["accounts"][item["owner_ref"]]["user_id"],
            )
        ids = [
            {
                r["values"]["id"]
                for r in self.data["rows"]
                if r["owner_ref"] == owner and "id" in r["values"]
            }
            for owner in demo.ACCOUNTS
        ]
        self.assertFalse(ids[0] & ids[1])

    def test_dates_are_aware_ordered_and_same_utc_day(self):
        from datetime import UTC

        for item in self.data["rows"]:
            values = item["values"]
            for key in ("timestamp", "measured_at", "created_at", "updated_at"):
                if key in values:
                    at = datetime.fromisoformat(values[key])
                    self.assertEqual(at.date(), at.astimezone(UTC).date())
                    self.assertLessEqual(demo.START, at.date())
                    self.assertLessEqual(at.date(), demo.END)
        measurements = [
            r["values"]
            for r in self.data["rows"]
            if r["table"] == "body_measurements" and r["owner_ref"] == "primary"
        ]
        weights = [r["weight_kg"] for r in measurements]
        self.assertEqual((weights[0], weights[-1]), (73.4, 72.2))
        self.assertTrue(any(b > a for a, b in zip(weights, weights[1:], strict=False)))
        self.assertEqual(
            sorted(r["measured_at"] for r in measurements),
            [r["measured_at"] for r in measurements],
        )

    def test_body_composition_current_legacy_and_history_agree(self):
        for owner in demo.ACCOUNTS:
            by_table = {
                t: [
                    r["values"]
                    for r in self.data["rows"]
                    if r["owner_ref"] == owner and r["table"] == t
                ]
                for t in demo.TABLES
            }
            latest = by_table["body_measurements"][-1]
            self.assertEqual(latest["source"], "inbody")
            for key in ("weight_kg", "height_cm"):
                self.assertEqual(latest[key], by_table["body_profiles"][0][key])
                self.assertEqual(latest[key], by_table["inbody_profiles"][0][key])
            for m in by_table["body_measurements"]:
                self.assertAlmostEqual(
                    m["body_fat_mass_kg"],
                    m["weight_kg"] * m["body_fat_pct"] / 100,
                    delta=0.051,
                )
                for key in (
                    "skeletal_muscle_mass_kg",
                    "body_fat_mass_kg",
                    "total_body_water_kg",
                ):
                    self.assertLess(m[key], m["weight_kg"])

    def test_actual_dashboard_service_and_calorie_formula(self):
        from personai_api.services.inbody import calculate_calories, get_mets

        stats = demo.statistics(self.data)
        for owner in demo.ACCOUNTS:
            rows = [
                r["values"]
                for r in self.data["rows"]
                if r["table"] == "workout_records" and r["owner_ref"] == owner
            ]
            self.assertEqual(
                sum(d["total_reps"] for d in stats[owner]["daily"]),
                sum(r["reps"] for r in rows),
            )
            self.assertEqual(
                sum(s["session_count"] for s in stats[owner]["exercise_summary"]),
                len(rows),
            )
            for r in rows:
                week = (
                    datetime.fromisoformat(r["timestamp"]).date() - demo.START
                ).days // 7
                weights = (
                    [73.4, 73.1, 73.3, 72.8, 72.6, 72.7, 72.3, 72.2]
                    if owner == "primary"
                    else [65.5, 65.6, 65.2, 65.0]
                )
                weight = weights[week if owner == "primary" else week - 4]
                self.assertEqual(
                    r["calories_burned"],
                    calculate_calories(
                        get_mets(r["exercise_type"], r["avg_intensity"]),
                        weight,
                        r["duration_sec"] / 60,
                    ),
                )

    def test_empty_and_cross_user_scenarios(self):
        from personai_api.services.inbody import (
            generate_daily_summary,
            generate_workout_summary,
        )

        empty = self.data["scenarios"]["empty"]
        self.assertEqual(empty["rows"], [])
        self.assertEqual(empty["expected_state"], "unknown")
        self.assertTrue(generate_daily_summary([]).empty)
        self.assertTrue(generate_workout_summary([]).empty)
        case = self.data["scenarios"]["cross_user"]
        target = next(
            r
            for r in self.data["rows"]
            if r["values"].get("id") == case["measurement_id"]
        )
        self.assertNotEqual(case["actor_ref"], target["owner_ref"])
        self.assertEqual((case["get_status"], case["patch_status"]), (404, 404))

    def test_pk_scenarios_use_source_constants_and_no_persistence(self):
        import ast

        tree = ast.parse((demo.ROOT / "src/personai_api/routers/pk.py").read_text())
        constants = {
            n.targets[0].id: ast.literal_eval(n.value)
            for n in tree.body
            if isinstance(n, ast.Assign)
            and isinstance(n.targets[0], ast.Name)
            and n.targets[0].id
            in {"EXERCISE_TYPES", "PREPARE_SECONDS", "MATCH_SECONDS"}
        }
        for case in self.data["scenarios"]["pk"]:
            self.assertIn(case["exercise_type"], constants["EXERCISE_TYPES"])
            self.assertEqual(case["storage"], "memory-only")
            self.assertEqual(case["countdown_seconds"], constants["PREPARE_SECONDS"])
            self.assertEqual(case["duration_seconds"], constants["MATCH_SECONDS"])
            for updates in case["score_updates"].values():
                self.assertEqual(updates, list(range(1, updates[-1] + 1)))
        self.assertFalse(any("pk" in r["table"] for r in self.data["rows"]))

    def test_mutated_fields_are_rejected(self):
        changes = [
            ("workout_records", "exercise_type", "running"),
            ("workout_records", "reps", -1),
            ("workout_records", "sets", 0),
            ("workout_records", "calories_burned", float("nan")),
            ("workout_records", "timestamp", "2026-11-06T13:00:00+08:00"),
            ("workout_records", "timestamp", "2026-10-01T13:00:00"),
            ("body_measurements", "body_fat_pct", 90),
            ("body_measurements", "skeletal_muscle_mass_kg", 150),
        ]
        for table, field, value in changes:
            with self.subTest(field=field):
                data = copy.deepcopy(self.data)
                next(r for r in data["rows"] if r["table"] == table)["values"][
                    field
                ] = value
                with self.assertRaises(ValueError):
                    demo.validate_dataset(data)
        for mutation in (
            lambda d: d["rows"][0].update(owner_ref="unknown"),
            lambda d: d["rows"][0]["values"].update(user_id="invented"),
            lambda d: d.update(synthetic=False),
            lambda d: d["rows"].append(copy.deepcopy(d["rows"][0])),
        ):
            data = copy.deepcopy(self.data)
            mutation(data)
            with self.assertRaises(demo.Rejected):
                demo.validate_dataset(data)

    def test_idempotency_fresh_complete_and_partial(self):
        mapping = self.mapping()
        rows = demo.materialize(self.data, mapping)
        for count, state in (
            (0, "fresh"),
            (1, "partial"),
            (52, "partial"),
            (104, "complete"),
        ):
            with self.subTest(count=count):
                inventory = self.inventory(mapping, rows[:count])
                first = demo.plan(self.data, mapping, inventory)
                self.assertEqual(first, demo.plan(self.data, mapping, inventory))
                self.assertEqual(
                    (first["state"], first["matched"], first["missing"]),
                    (state, count, 104 - count),
                )
                self.assertFalse(first["writes_enabled"])
                self.assertEqual(inventory["rows"], rows[:count])

    def test_conflicts_unrelated_rows_duplicates_and_changed_binding_fail_closed(self):
        mapping = self.mapping()
        rows = demo.materialize(self.data, mapping)
        for mutate in (
            lambda i: i["rows"][0]["row"].update(user_id=str(uuid4())),
            lambda i: i["rows"][0]["row"].update(body_fat_pct=1),
            lambda i: i["rows"][0]["row"].update(id="unrelated-record"),
            lambda i: i["rows"].append(copy.deepcopy(i["rows"][0])),
            lambda i: i.update(binding_sha256="changed"),
            lambda i: i.update(fixture_sha256="changed"),
        ):
            inventory = self.inventory(mapping, copy.deepcopy(rows))
            mutate(inventory)
            with self.assertRaises(demo.Rejected):
                demo.plan(self.data, mapping, inventory)

    def test_missing_colliding_and_inconsistent_identities(self):
        mutations = [
            lambda m: m["accounts"].pop("secondary"),
            lambda m: m["accounts"]["primary"].update(user_id=None),
            lambda m: m["accounts"]["primary"].update(jwt_subject="wrong"),
            lambda m: m["accounts"]["primary"].update(email="real@example.com"),
            lambda m: m["accounts"]["secondary"].update(
                user_id=m["accounts"]["primary"]["user_id"],
                jwt_subject=m["accounts"]["primary"]["user_id"],
            ),
        ]
        for mutate in mutations:
            mapping = self.mapping()
            mutate(mapping)
            with self.assertRaises(demo.Rejected):
                demo.validate_mapping(mapping)
        with self.assertRaises(demo.Rejected):
            demo.validate_mapping(
                demo.read_json(demo.DEFAULT_ARTIFACTS / "mapping.NOT_BOUND.json")
            )

    def test_target_profile_and_missing_schema_rejection(self):
        demo.validate_target(demo.TARGET)
        for key, value in (
            ("profile", "demo-public"),
            ("host", "db.supabase.co"),
            ("database", "personai"),
            ("port", 5432),
            ("port", "55433"),
            ("system_identifier", "wrong"),
            ("migration_head", "0003"),
            ("auth_schema", None),
            ("api_schema", None),
            ("auth_ddl_sha256", "changed"),
        ):
            target = dict(demo.TARGET)
            target[key] = value
            with self.assertRaises(demo.Rejected):
                demo.validate_target(target)
        for profile in (
            "demo-public",
            "development",
            "supabase",
            "emergency-demo",
            "unknown",
        ):
            self.assertEqual(self.invoke("dry-run", "--profile", profile)[0], 2)
        with tempfile.TemporaryDirectory() as temp:
            self.assertEqual(self.invoke("validate", "--web-root", temp)[0], 2)

    def test_cli_commands_and_disabled_seed(self):
        for command in ("validate", "preview", "dry-run", "status"):
            code, out, err = self.invoke(command)
            self.assertEqual((code, err), (0, ""))
            self.assertIsInstance(json.loads(out), dict)
        code, out, err = self.invoke("seed", "--artifacts", "/nonexistent")
        self.assertEqual((code, out), (2, ""))
        self.assertIn("E_SEED_DISABLED", err)
        self.assertEqual(self.invoke("dry-run", "--mapping", "/nonexistent")[0], 2)

    def test_cli_bound_partial_plan(self):
        mapping = self.mapping()
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            (path / "mapping.json").write_bytes(demo.encoded(mapping))
            (path / "inventory.json").write_bytes(
                demo.encoded(
                    self.inventory(mapping, demo.materialize(self.data, mapping)[:2])
                )
            )
            code, out, err = self.invoke(
                "status",
                "--mapping",
                str(path / "mapping.json"),
                "--inventory",
                str(path / "inventory.json"),
            )
            self.assertEqual((code, err), (0, ""))
            self.assertEqual(json.loads(out)["state"], "partial")

    def test_generator_repeatable_and_refuses_changed_artifacts(self):
        with tempfile.TemporaryDirectory() as temp:
            self.assertEqual(self.invoke("generate", "--artifacts", temp)[0], 0)
            before = {p.name: p.read_bytes() for p in Path(temp).iterdir()}
            self.assertEqual(self.invoke("generate", "--artifacts", temp)[0], 0)
            self.assertEqual(
                before, {p.name: p.read_bytes() for p in Path(temp).iterdir()}
            )
            p = Path(temp) / "dataset.json"
            p.write_text("do not overwrite")
            self.assertEqual(self.invoke("generate", "--artifacts", temp)[0], 2)
            self.assertEqual(p.read_text(), "do not overwrite")

    def test_no_secret_exposure_in_errors_and_no_credentials_in_dataset(self):
        secret = "sentinel-private-credential-never-echo"
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "input.json"
            path.write_text('{"private": "' + secret)  # invalid JSON
            code, out, err = self.invoke("status", "--target", str(path))
            self.assertEqual(code, 2)
            self.assertNotIn(secret, out + err)
            path.write_text('{"profile": "' + secret + '"}')
            self.assertNotIn(
                secret, "".join(self.invoke("status", "--target", str(path))[1:])
            )
        self.assertNotIn(
            secret, "".join(self.invoke("validate", "--unknown", secret)[1:])
        )
        serialized = demo.encoded(self.data).decode()
        for key in (
            '"password"',
            '"token"',
            '"password_hash"',
            '"DATABASE_URL"',
            '"privateKey"',
        ):
            self.assertNotIn(key, serialized)

    def test_duplicate_json_keys_and_noncanonical_fixture_bytes_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            p = Path(temp) / "input.json"
            p.write_text('{"key":1,"key":2}')
            with self.assertRaises(demo.Rejected):
                demo.read_json(p)
            p.write_text('{"key":NaN}')
            with self.assertRaises(demo.Rejected):
                demo.read_json(p)
            self.assertEqual(self.invoke("generate", "--artifacts", temp)[0], 0)
            p = Path(temp) / "dataset.json"
            p.write_bytes(p.read_bytes() + b" ")
            with self.assertRaises(demo.Rejected):
                demo.load_package(Path(temp))

    def test_auxiliary_artifacts_and_ignored_arguments_fail_closed(self):
        with tempfile.TemporaryDirectory() as temp:
            self.assertEqual(self.invoke("generate", "--artifacts", temp)[0], 0)
            p = Path(temp) / "mapping.NOT_BOUND.json"
            p.write_text('{"password":"sentinel"}')
            with self.assertRaises(demo.Rejected):
                demo.load_package(Path(temp))
            code, out, err = self.invoke("validate", "--artifacts", temp)
            self.assertEqual(code, 2)
            self.assertNotIn("sentinel", out + err)
        for command in ("validate", "preview", "generate"):
            self.assertEqual(
                self.invoke(command, "--mapping", "/absent", "--inventory", "/absent")[
                    0
                ],
                2,
            )

    def test_cli_no_network_driver_application_imports_or_env_reads(self):
        # Fresh interpreter, hostile ambient settings, audit barrier installed BEFORE
        # CLI import. Any network call, DB/app import or .env read fails the test.
        bootstrap = r"""
import builtins, os, runpy, sys
blocked = ('sqlalchemy', 'psycopg', 'sqlite3', 'dotenv', 'personai_api.database',
           'personai_api.config', 'personai_api.auth',
           'personai_api.main', 'personai_api.routers')
def audit(event, args):
    if event.startswith(('socket.', 'sqlite3.', 'subprocess.', 'os.system')):
        raise RuntimeError('UNEXPECTED_IO')
    if event == 'open' and str(args[0]).endswith(('.env', '.env.local')):
        raise RuntimeError('UNEXPECTED_ENV_READ')
sys.addaudithook(audit)
original = builtins.__import__
def safe_import(name, *args, **kwargs):
    if any(name == prefix or name.startswith(prefix + '.') for prefix in blocked):
        raise RuntimeError('UNEXPECTED_APP_OR_DRIVER_IMPORT')
    return original(name, *args, **kwargs)
builtins.__import__ = safe_import
sys.argv = [sys.argv[1], *sys.argv[2:]]
runpy.run_path(sys.argv[0], run_name='__main__')
"""
        with tempfile.TemporaryDirectory() as temp:
            for command in (
                "generate",
                "validate",
                "preview",
                "dry-run",
                "status",
                "seed",
            ):
                args = [
                    sys.executable,
                    "-c",
                    bootstrap,
                    str(demo.ROOT / "scripts/demo_dataset.py"),
                    command,
                ]
                if command == "generate":
                    args += ["--artifacts", temp]
                result = subprocess.run(
                    args,
                    capture_output=True,
                    text=True,
                    env={
                        **os.environ,
                        "DATABASE_URL": "postgresql://sentinel@forbidden.invalid/db",
                        "AUTH_JWKS_URL": "https://forbidden.invalid/jwks",
                    },
                    timeout=30,
                )
                self.assertEqual(
                    result.returncode,
                    2 if command == "seed" else 0,
                    msg=result.stdout + result.stderr,
                )
                self.assertNotIn("sentinel", result.stdout + result.stderr)
                self.assertNotIn("UNEXPECTED", result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()

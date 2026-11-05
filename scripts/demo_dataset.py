#!/usr/bin/env python3
"""Synthetic demo data tools: local files only; no database or account write path."""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import random
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path
from uuid import NAMESPACE_URL, UUID, uuid5
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
WEB_ROOT = ROOT.parent / "personai-web"
DEFAULT_ARTIFACTS = ROOT / "fixtures/synthetic-demo/v1"
VERSION = "personai-synthetic-demo-v1"
SEED = 20261105
LABEL = "SYNTHETIC DEMO DATA — fictional, not camera or clinical measurements"
TZ = ZoneInfo("Asia/Taipei")
END = date(2026, 11, 5)
START = END - timedelta(days=55)
ACCOUNTS = {
    "primary": {"name": "Demo Athlete", "email": "demo.athlete@example.test"},
    "secondary": {"name": "Demo Rival", "email": "demo.rival@example.test"},
}
TABLES = ("workout_records", "body_measurements", "body_profiles", "inbody_profiles")
TARGET = {
    "profile": "demo-local",
    "postgres_version": "17.11",
    "system_identifier": "7704493845288903069",
    "host": "127.0.0.1",
    "port": 55433,
    "database": "personai_demo_release",
    "api_schema": "public",
    "auth_schema": "personai_auth",
    "migration_head": "0004",
    "auth_ddl_sha256": (
        "49d89b5e28296f096f7f770e6b62cf5c824cc89badfd523943e741d7ab8a790c"
    ),
}
API_SOURCES = [
    "scripts/demo_dataset.py",
    "src/personai_api/db_models.py",
    "src/personai_api/models/workout_schema.py",
    "src/personai_api/models/body_profile_schema.py",
    "src/personai_api/models/inbody_schema.py",
    "src/personai_api/services/inbody.py",
    "src/personai_api/routers/workout.py",
    "src/personai_api/routers/body_profile.py",
    "src/personai_api/routers/inbody.py",
    "src/personai_api/routers/pk.py",
    "src/personai_api/auth.py",
    "alembic/versions/0001_create_application_tables.py",
    "alembic/versions/0002_protect_public_tables.py",
    "alembic/versions/0003_create_body_profile_architecture.py",
    "alembic/versions/0004_make_workout_calories_nullable.py",
]
WEB_SOURCES = [
    "src/lib/auth.ts",
    "src/lib/auth-client.ts",
    "src/app/register/page.tsx",
    "src/app/page.tsx",
    "src/app/history/page.tsx",
    "src/lib/calorie-coverage.ts",
    "config/database/demo-local/20-better-auth.generated.NOT_APPROVED.sql",
    "config/database/demo-local/contract.json",
]


class Rejected(ValueError):
    """Only fixed error codes are emitted, never rejected input or secrets."""


def require(condition, code):
    if not condition:
        raise Rejected(code)


def encoded(value):
    return (
        json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
        + "\n"
    ).encode()


def digest(value):
    return hashlib.sha256(encoded(value)).hexdigest()


def stamp(day, hour=12, minute=0):
    return datetime.combine(day, time(hour, minute), TZ).isoformat()


def stable_id(owner, kind, ordinal):
    return str(uuid5(NAMESPACE_URL, f"{VERSION}/{owner}/{kind}/{ordinal}"))


def app_contract():
    """AST inspection, never import db_models/database/config/routers or .env."""
    module = ast.parse((ROOT / "src/personai_api/db_models.py").read_text())
    tables = {}
    for cls in (node for node in module.body if isinstance(node, ast.ClassDef)):
        table = next(
            (
                ast.literal_eval(node.value)
                for node in cls.body
                if isinstance(node, ast.Assign)
                and any(
                    isinstance(t, ast.Name) and t.id == "__tablename__"
                    for t in node.targets
                )
            ),
            None,
        )
        if table:
            tables[table] = {
                n.target.id
                for n in cls.body
                if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name)
            }
    require(set(tables) == set(TABLES), "E_TABLE_CONTRACT")
    return tables


def source_pins(web_root=WEB_ROOT):
    result = {}
    for repo, root, paths in (
        ("api", ROOT, API_SOURCES),
        ("web", web_root, WEB_SOURCES),
    ):
        for path in paths:
            require((root / path).is_file(), "E_MISSING_SOURCE_SCHEMA")
            result[f"{repo}/{path}"] = hashlib.sha256(
                (root / path).read_bytes()
            ).hexdigest()
    require(
        result["web/" + WEB_SOURCES[-2]] == TARGET["auth_ddl_sha256"],
        "E_AUTH_DDL_DRIFT",
    )
    return result


def generate():
    """Stable row templates; owner_ref is metadata, never an actual auth user ID."""
    from personai_api.services.inbody import calculate_calories, get_mets

    rng = random.Random(SEED)
    rows = []
    for owner, height, weights, fats, age in (
        (
            "primary",
            175.0,
            [73.4, 73.1, 73.3, 72.8, 72.6, 72.7, 72.3, 72.2],
            [22.4, 22.1, 22.2, 21.9, 21.6, 21.7, 21.3, 21.1],
            24,
        ),
        ("secondary", 168.0, [65.5, 65.6, 65.2, 65.0], [24.5, 24.6, 24.2, 24.0], 26),
    ):
        measurements = []
        for week, (weight, fat) in enumerate(zip(weights, fats, strict=True)):
            # Primary InBody history at weeks 1, 3, 5, 8; latest aligns with basics.
            is_inbody = week in ({0, 2, 4, 7} if owner == "primary" else {0, 3})
            day = START + timedelta(
                days=week * 7
                + (6 if week == len(weights) - 1 else 0)
                + (28 if owner == "secondary" else 0)
            )
            values = {
                "id": stable_id(owner, "measurement", week),
                "source": "inbody" if is_inbody else "manual",
                "source_label": "Synthetic demo InBody"
                if is_inbody
                else "Synthetic demo manual",
                "measured_at": stamp(day),
                "created_at": stamp(day, 12, 5),
                "updated_at": stamp(day, 12, 5),
                "height_cm": height,
                "weight_kg": weight,
                "body_fat_pct": fat,
                "skeletal_muscle_mass_kg": round(
                    (31.2 if owner == "primary" else 25.8)
                    + week * 0.04
                    + rng.uniform(-0.12, 0.12),
                    1,
                ),
                "body_fat_mass_kg": round(weight * fat / 100, 1),
                "total_body_water_kg": round(weight * (1 - fat / 100) * 0.73, 1),
                "visceral_fat_level": 7 if owner == "primary" else 6,
                "legacy_age": age if is_inbody else None,
                "legacy_gender": "male" if is_inbody else None,
            }
            measurements.append(values)
            rows.append(
                {"owner_ref": owner, "table": "body_measurements", "values": values}
            )
        latest = measurements[-1]
        rows.append(
            {
                "owner_ref": owner,
                "table": "body_profiles",
                "values": {
                    "height_cm": height,
                    "weight_kg": latest["weight_kg"],
                    "updated_at": latest["updated_at"],
                },
            }
        )
        rows.append(
            {
                "owner_ref": owner,
                "table": "inbody_profiles",
                "values": {
                    **{
                        key: latest[key]
                        for key in (
                            "height_cm",
                            "weight_kg",
                            "body_fat_pct",
                            "skeletal_muscle_mass_kg",
                            "body_fat_mass_kg",
                            "total_body_water_kg",
                            "visceral_fat_level",
                            "measured_at",
                        )
                    },
                    "age": age,
                    "gender": "male",
                },
            }
        )
        for week in range(8 if owner == "primary" else 4):
            # Four training days/week; rival trains three/week in the final four weeks.
            offsets = (0, 2, 4, 6) if owner == "primary" else (1, 3, 6)
            for offset in offsets:
                day = START + timedelta(
                    days=week * 7 + offset + (28 if owner == "secondary" else 0)
                )
                for ex_index, exercise in enumerate(("squat", "pushup")):
                    sets = rng.choice([2, 3, 3])
                    per_set = (
                        (10 if exercise == "squat" else 5)
                        + week // 2
                        + rng.randint(-2, 2)
                    )
                    reps = sets * per_set
                    intensity = (
                        "light" if (week == 0 or rng.random() < 0.18) else "moderate"
                    )
                    # Active movement only, excluding inter-set rest; no camera data.
                    seconds_per_rep = (
                        rng.uniform(5.1, 5.7)
                        if intensity == "light"
                        else rng.uniform(3.0, 4.8)
                    )
                    duration = round(reps * seconds_per_rep, 1)
                    weight = weights[week]
                    values = {
                        "id": stable_id(owner, exercise, f"{week}-{offset}"),
                        "exercise_type": exercise,
                        "reps": reps,
                        "sets": sets,
                        "duration_sec": duration,
                        "calories_burned": calculate_calories(
                            get_mets(exercise, intensity), weight, duration / 60
                        ),
                        "avg_intensity": intensity,
                        "errors_count": rng.randint(0, max(1, reps // 9)),
                        "timestamp": stamp(
                            day, 13, 10 + ex_index * 20 + rng.randint(0, 4)
                        ),
                    }
                    rows.append(
                        {
                            "owner_ref": owner,
                            "table": "workout_records",
                            "values": values,
                        }
                    )
    return {
        "dataset_version": VERSION,
        "label": LABEL,
        "synthetic": True,
        "seed": SEED,
        "reference_date": END.isoformat(),
        "timezone": "Asia/Taipei",
        "window": {"start": START.isoformat(), "end": END.isoformat(), "days": 56},
        "accounts": ACCOUNTS,
        "rows": rows,
        "scenarios": {
            "empty": {
                "label": LABEL,
                "owner_ref": "empty-scenario-only",
                "rows": [],
                "expected_state": "unknown",
                "inbody_status": 404,
            },
            "cross_user": {
                "actor_ref": "secondary",
                "target_owner_ref": "primary",
                "measurement_id": stable_id("primary", "measurement", 0),
                "get_status": 404,
                "patch_status": 404,
                "workouts": "actor-owned only",
            },
            "pk": [
                {
                    "label": LABEL,
                    "exercise_type": ex,
                    "room": room,
                    "players": ["primary", "secondary"],
                    "storage": "memory-only",
                    "ready": [True, True],
                    "countdown_seconds": 10,
                    "duration_seconds": 60,
                    "score_updates": {
                        "primary": list(range(1, a + 1)),
                        "secondary": list(range(1, b + 1)),
                    },
                    "expected_results": results,
                    "negative_cases": [
                        "duplicate-user",
                        "exercise-mismatch",
                        "score-jump",
                        "late-score",
                        "disconnect",
                        "unauthenticated",
                    ],
                }
                for ex, room, a, b, results in (
                    ("squat", "1357", 18, 15, ["win", "lose"]),
                    ("pushup", "2468", 10, 10, ["draw", "draw"]),
                )
            ],
        },
    }


def validate_dataset(data):
    from personai_api.models.body_profile_schema import (
        BodyMeasurementCreate,
        BodyProfilePatch,
    )
    from personai_api.models.inbody_schema import InBodyInput
    from personai_api.models.workout_schema import WorkoutRecordInput
    from personai_api.services.inbody import ExerciseIntensity, ExerciseType

    require(
        data.get("synthetic") is True and data.get("label") == LABEL,
        "E_SYNTHETIC_LABEL",
    )
    require(data.get("accounts") == ACCOUNTS, "E_ACCOUNT_PLAN")
    contract = app_contract()
    seen = set()
    for item in data["rows"]:
        require(set(item) == {"owner_ref", "table", "values"}, "E_ROW_SHAPE")
        owner, table, values = item["owner_ref"], item["table"], item["values"]
        require(owner in ACCOUNTS and table in TABLES, "E_OWNERSHIP")
        require(set(values) == contract[table] - {"user_id"}, "E_COLUMNS")
        identity = (table, values.get("id", owner))
        require(identity not in seen, "E_DUPLICATE_ID")
        seen.add(identity)
        for key in ("timestamp", "measured_at", "created_at", "updated_at"):
            if key in values:
                at = datetime.fromisoformat(values[key])
                require(
                    at.utcoffset() == timedelta(hours=8) and START <= at.date() <= END,
                    "E_TIMESTAMP",
                )
        if table == "workout_records":
            payload = {k: values[k] for k in WorkoutRecordInput.model_fields}
            WorkoutRecordInput.model_validate(payload)
            ExerciseType(values["exercise_type"])
            ExerciseIntensity(values["avg_intensity"])
            require(0 <= values["errors_count"] <= values["reps"], "E_ERRORS")
            require(3 <= values["reps"] / values["sets"] <= 20, "E_REPS")
            require(2 <= values["duration_sec"] / values["reps"] <= 6, "E_DURATION")
            require(0 < values["calories_burned"] < 100, "E_CALORIES")
        elif table == "body_measurements":
            BodyMeasurementCreate.model_validate(
                {
                    k: v
                    for k, v in values.items()
                    if k in BodyMeasurementCreate.model_fields
                }
            )
            require(
                values["measured_at"] <= values["created_at"] == values["updated_at"],
                "E_MEASUREMENT_ORDER",
            )
            require(
                abs(
                    values["weight_kg"] * values["body_fat_pct"] / 100
                    - values["body_fat_mass_kg"]
                )
                <= 0.051,
                "E_BODY_FAT",
            )
        elif table == "body_profiles":
            BodyProfilePatch.model_validate(values)
        else:
            InBodyInput.model_validate(values)
    # v1 is immutable: reject drift in counts, scenarios, physiological trends,
    # calorie formula, seed, timestamps and ownership, including extra metadata.
    require(encoded(data) == encoded(generate()), "E_DATASET_VERSION_DRIFT")


def statistics(data):
    from personai_api.services.inbody import (
        WorkoutRecord,
        generate_daily_summary,
        generate_workout_summary,
    )

    result = {}
    for owner in ACCOUNTS:
        owned = [r for r in data["rows"] if r["owner_ref"] == owner]
        workouts = [r["values"] for r in owned if r["table"] == "workout_records"]
        records = [
            WorkoutRecord(user_id=owner, **{k: v for k, v in r.items() if k != "id"})
            for r in workouts
        ]
        daily = generate_daily_summary(records).to_dict(orient="records")
        measurements = [r["values"] for r in owned if r["table"] == "body_measurements"]
        result[owner] = {
            "rows_by_table": {t: sum(r["table"] == t for r in owned) for t in TABLES},
            "training_days": len(daily),
            "rest_days_in_56_day_window": 56 - len(daily),
            "inbody_history_snapshots": sum(
                m["source"] == "inbody" for m in measurements
            ),
            "total_reps": sum(r["reps"] for r in workouts),
            "total_sets": sum(r["sets"] for r in workouts),
            "active_duration_min": round(
                sum(r["duration_sec"] for r in workouts) / 60, 2
            ),
            "estimated_calories_kcal": round(
                sum(r["calories_burned"] for r in workouts), 1
            ),
            "weight_kg": {
                "start": measurements[0]["weight_kg"],
                "end": measurements[-1]["weight_kg"],
            },
            "exercise_summary": generate_workout_summary(records).to_dict(
                orient="records"
            ),
            "weekly": [
                {
                    "start": (START + timedelta(days=w * 7)).isoformat(),
                    "training_days": sum(
                        START + timedelta(days=w * 7)
                        <= date.fromisoformat(d["date"])
                        < START + timedelta(days=(w + 1) * 7)
                        for d in daily
                    ),
                    "reps": sum(
                        r["reps"]
                        for r in workouts
                        if START + timedelta(days=w * 7)
                        <= date.fromisoformat(r["timestamp"][:10])
                        < START + timedelta(days=(w + 1) * 7)
                    ),
                }
                for w in range(8)
            ],
            "daily": daily,
        }
    return result


def auxiliary_artifacts():
    return {
        "mapping.NOT_BOUND.json": {
            "dataset_version": VERSION,
            "accounts": {
                k: {**v, "user_id": None, "jwt_subject": None}
                for k, v in ACCOUNTS.items()
            },
        },
        "target.REQUIRED_NOT_VERIFIED.json": TARGET,
    }


def manifest(data, web_root=WEB_ROOT):
    return {
        "dataset_version": VERSION,
        "label": LABEL,
        "synthetic": True,
        "fixture_sha256": digest(data),
        "auxiliary_sha256": {k: digest(v) for k, v in auxiliary_artifacts().items()},
        "seed": SEED,
        "reference_date": END.isoformat(),
        "timezone": "Asia/Taipei",
        "row_count": len(data["rows"]),
        "statistics": statistics(data),
        "source_sha256": source_pins(web_root),
        "execution": {
            "accounts_created": False,
            "database_connected": False,
            "records_written": 0,
            "seed_enabled": False,
        },
    }


def read_json(path):
    require(path.is_file() and not path.is_symlink(), "E_INPUT_FILE")

    def unique(pairs):
        result = {}
        for key, value in pairs:
            require(key not in result, "E_DUPLICATE_JSON_KEY")
            result[key] = value
        return result

    return json.loads(
        path.read_text(),
        object_pairs_hook=unique,
        parse_constant=lambda _: (_ for _ in ()).throw(Rejected("E_NONFINITE")),
    )


def load_package(directory=DEFAULT_ARTIFACTS, web_root=WEB_ROOT):
    data = read_json(directory / "dataset.json")
    require(
        (directory / "dataset.json").read_bytes() == encoded(data), "E_FIXTURE_BYTES"
    )
    validate_dataset(data)
    for name, value in auxiliary_artifacts().items():
        read_json(directory / name)
        require((directory / name).read_bytes() == encoded(value), "E_AUXILIARY_DRIFT")
    require(
        read_json(directory / "manifest.json") == manifest(data, web_root),
        "E_MANIFEST_DRIFT",
    )
    return data


def validate_target(target):
    # Local claimed evidence only, never admission to a live write workflow.
    require(encoded(target) == encoded(TARGET), "E_TARGET")


def validate_mapping(mapping):
    require(
        set(mapping) == {"dataset_version", "accounts"}
        and mapping["dataset_version"] == VERSION,
        "E_MAPPING_VERSION",
    )
    require(set(mapping["accounts"]) == set(ACCOUNTS), "E_MAPPING_ACCOUNTS")
    ids = []
    for owner, identity in ACCOUNTS.items():
        value = mapping["accounts"][owner]
        require(
            set(value) == {"user_id", "jwt_subject", "name", "email"}, "E_MAPPING_SHAPE"
        )
        require(
            value["name"] == identity["name"] and value["email"] == identity["email"],
            "E_MAPPING_IDENTITY",
        )
        uid = value["user_id"]
        require(
            isinstance(uid, str) and uid == value["jwt_subject"], "E_MAPPING_SUBJECT"
        )
        try:
            require(str(UUID(uid)) == uid, "E_MAPPING_ID")
        except (ValueError, TypeError, AttributeError):
            raise Rejected("E_MAPPING_ID") from None
        require(UUID(uid).version == 4, "E_MAPPING_ID")
        ids.append(uid)
    require(len(set(ids)) == len(ids), "E_MAPPING_COLLISION")


def materialize(data, mapping):
    validate_dataset(data)
    validate_mapping(mapping)
    return [
        {
            "table": item["table"],
            "row": {
                **item["values"],
                "user_id": mapping["accounts"][item["owner_ref"]]["user_id"],
            },
        }
        for item in data["rows"]
    ]


def plan(data, mapping, inventory):
    """Compare an UNTRUSTED offline inventory to the exact bound row plan.

    Never queries, writes, treats a receipt as live evidence, or skips conflicts.
    """
    expected = materialize(data, mapping)
    require(
        set(inventory)
        == {"dataset_version", "fixture_sha256", "binding_sha256", "rows"},
        "E_INVENTORY_SHAPE",
    )
    require(
        inventory["dataset_version"] == VERSION
        and inventory["fixture_sha256"] == digest(data)
        and inventory["binding_sha256"] == digest(mapping),
        "E_INVENTORY_BINDING",
    )

    def key(item):
        require(
            set(item) == {"table", "row"} and item["table"] in TABLES, "E_INVENTORY_ROW"
        )
        row = item["row"]
        require(isinstance(row, dict) and "user_id" in row, "E_INVENTORY_OWNER")
        pk = row.get("id") if item["table"] in TABLES[:2] else row["user_id"]
        require(isinstance(pk, str), "E_INVENTORY_ID")
        return item["table"], pk

    wanted = {key(item): item for item in expected}
    actual = {}
    for item in inventory["rows"]:
        pk = key(item)
        require(pk not in actual, "E_INVENTORY_DUPLICATE")
        require(
            pk in wanted and encoded(item) == encoded(wanted[pk]),
            "E_EXISTING_DATA_CONFLICT",
        )
        actual[pk] = item
    missing = [item for pk, item in wanted.items() if pk not in actual]
    return {
        "mode": "OFFLINE PLAN ONLY",
        "writes_enabled": False,
        "state": "complete" if not missing else "fresh" if not actual else "partial",
        "matched": len(actual),
        "missing": len(missing),
        "planned_insert_keys": [list(key(item)) for item in missing],
        "database_verified": False,
    }


class OfflineParser(argparse.ArgumentParser):
    def error(self, message):
        raise Rejected("E_ARGUMENTS")


def main(argv=None):
    parser = OfflineParser(description=__doc__)
    parser.add_argument(
        "command",
        choices=["generate", "validate", "preview", "dry-run", "status", "seed"],
    )
    parser.add_argument("--artifacts", type=Path, default=DEFAULT_ARTIFACTS)
    parser.add_argument("--web-root", type=Path, default=WEB_ROOT)
    parser.add_argument("--profile", default="demo-local")
    parser.add_argument("--mapping", type=Path)
    parser.add_argument("--inventory", type=Path)
    parser.add_argument("--target", type=Path)
    try:
        args = parser.parse_args(argv)
        # Absolute fail-closed branch BEFORE all file reads or application imports.
        require(
            args.command != "seed", "E_SEED_DISABLED_SEPARATE_AUTHORIZATION_REQUIRED"
        )
        require(args.profile == "demo-local", "E_PROFILE")
        require(
            (not args.mapping and not args.inventory)
            or (
                args.command in {"dry-run", "status"}
                and args.mapping
                and args.inventory
            ),
            "E_MAPPING_AND_INVENTORY_REQUIRED",
        )
        if args.target:
            validate_target(read_json(args.target))
        if args.command == "generate":
            data = generate()
            validate_dataset(data)
            result = manifest(data, args.web_root)
            files = {
                "dataset.json": data,
                "manifest.json": result,
                **auxiliary_artifacts(),
            }
            # Immutable package: refuse to overwrite any differing existing bytes.
            for name, value in files.items():
                dest = args.artifacts / name
                require(not dest.is_symlink(), "E_OUTPUT_SYMLINK")
                require(
                    not dest.exists() or dest.read_bytes() == encoded(value),
                    "E_OUTPUT_EXISTS",
                )
            args.artifacts.mkdir(parents=True, exist_ok=True)
            for name, value in files.items():
                dest = args.artifacts / name
                if not dest.exists():
                    with dest.open("xb") as output:
                        output.write(encoded(value))
            print(
                json.dumps(
                    {
                        "result": "GENERATED SYNTHETIC OFFLINE PACKAGE",
                        "row_count": len(data["rows"]),
                        "fixture_sha256": digest(data),
                    }
                )
            )
            return 0
        data = load_package(args.artifacts, args.web_root)
        if args.command == "validate":
            result = {
                "result": "PASS (offline only)",
                "fixture_sha256": digest(data),
                "rows": len(data["rows"]),
                "database_verified": False,
            }
        elif args.command == "preview":
            result = {
                "label": LABEL,
                "reference_date": END.isoformat(),
                "statistics": statistics(data),
            }
        elif args.mapping and args.inventory:
            result = plan(data, read_json(args.mapping), read_json(args.inventory))
        else:
            require(
                not args.mapping and not args.inventory,
                "E_MAPPING_AND_INVENTORY_REQUIRED",
            )
            result = {
                "mode": "OFFLINE PLAN ONLY",
                "state": "unbound",
                "fixture_rows": len(data["rows"]),
                "writes_enabled": False,
                "required": [
                    "actual-account-mapping",
                    "fresh-complete-inventory",
                    "independent-write-approval",
                ],
                "database_verified": False,
            }
        print(encoded(result).decode(), end="")
        return 0
    except Exception as exc:
        # Pydantic/JSON/OS errors may include secrets or rejected physiological data.
        code = str(exc) if isinstance(exc, Rejected) else "E_INVALID_OFFLINE_INPUT"
        print(json.dumps({"result": "REJECTED", "code": code}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

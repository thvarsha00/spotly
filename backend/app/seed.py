import json
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

# Ensure backend root is on sys.path if executed directly as a script file
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.db import SessionLocal
from app.models.event import Event
from app.models.ticket_type import TicketType


def resolve_seed_path() -> Path:
    """Resolve seed_data.json relative to script location or project root."""
    project_root = BACKEND_DIR.parent
    candidate_paths = [
        project_root / "seed_data.json",
        BACKEND_DIR / "seed_data.json",
        Path.cwd() / "seed_data.json",
    ]
    for p in candidate_paths:
        if p.is_file():
            return p
    raise FileNotFoundError(
        f"Could not locate seed_data.json. Checked: {[str(p) for p in candidate_paths]}"
    )


def is_strict_int(val: Any) -> bool:
    """Check that value is strictly an int, rejecting bool, float, string, or null."""
    return type(val) is int


def validate_seed_data(data: Any) -> List[Dict[str, Any]]:
    """Validate JSON structure, field types, and invariants before database writes."""
    if not isinstance(data, list) or len(data) == 0:
        raise ValueError("seed_data.json must contain a non-empty array of event objects.")

    seen_event_ids = set()
    seen_ticket_ids = set()

    validated_events = []

    for event_idx, event in enumerate(data):
        if not isinstance(event, dict):
            raise ValueError(f"Event at index {event_idx} must be a JSON object, got {type(event).__name__}")

        # Validate required string fields
        for field in ["title", "city", "venue", "description"]:
            if field not in event:
                raise ValueError(f"Event at index {event_idx} missing required field '{field}'")
            val = event[field]
            if not isinstance(val, str) or not val.strip():
                raise ValueError(f"Event at index {event_idx} field '{field}' must be a non-empty string.")

        if "id" not in event or event["id"] is None:
            raise ValueError(f"Event at index {event_idx} missing required field 'id'")
        try:
            event_id = uuid.UUID(str(event["id"]))
        except ValueError:
            raise ValueError(f"Invalid UUID for event at index {event_idx}: {event['id']}")

        if event_id in seen_event_ids:
            raise ValueError(f"Duplicate event UUID detected in seed data: {event_id}")
        seen_event_ids.add(event_id)

        # Validate timestamp with explicit timezone
        if "starts_at" not in event or event["starts_at"] is None:
            raise ValueError(f"Event '{event['title']}' missing required field 'starts_at'")
        if not isinstance(event["starts_at"], str):
            raise ValueError(f"Event '{event['title']}' starts_at must be an ISO string.")
        try:
            starts_at = datetime.fromisoformat(event["starts_at"])
        except ValueError:
            raise ValueError(f"Invalid ISO-8601 starts_at for event '{event['title']}': {event['starts_at']}")

        if starts_at.tzinfo is None or starts_at.utcoffset() is None:
            raise ValueError(
                f"Event '{event['title']}' starts_at must include explicit timezone offset (naive timestamps rejected): {event['starts_at']}"
            )

        if event.get("status") not in ("draft", "published"):
            raise ValueError(f"Invalid status '{event.get('status')}' for event '{event['title']}'")

        category = event.get("category", "Music & Concerts")
        allowed_categories = {
            "Music & Concerts",
            "Technology & Conferences",
            "Comedy & Entertainment",
            "Arts & Creativity",
            "Food & Drink",
            "Sports & Fitness",
            "Lifestyle & Culture",
        }
        if not isinstance(category, str) or category not in allowed_categories:
            raise ValueError(f"Invalid category '{category}' for event '{event['title']}'")

        tiers = event.get("ticket_types")
        if not isinstance(tiers, list) or len(tiers) == 0:
            raise ValueError(f"Event '{event['title']}' must have a non-empty 'ticket_types' list.")

        seen_tier_names_in_event = set()
        validated_tiers = []

        for tier_idx, tier in enumerate(tiers):
            if not isinstance(tier, dict):
                raise ValueError(
                    f"Ticket tier at index {tier_idx} in event '{event['title']}' must be a JSON object, got {type(tier).__name__}"
                )

            if "id" not in tier or tier["id"] is None:
                raise ValueError(f"Tier at index {tier_idx} in event '{event['title']}' missing 'id'")
            try:
                tier_id = uuid.UUID(str(tier["id"]))
            except ValueError:
                raise ValueError(f"Invalid UUID for tier at index {tier_idx} in event '{event['title']}': {tier['id']}")

            if tier_id in seen_ticket_ids:
                raise ValueError(f"Duplicate ticket tier UUID detected: {tier_id}")
            seen_ticket_ids.add(tier_id)

            if "name" not in tier or not isinstance(tier["name"], str) or not tier["name"].strip():
                raise ValueError(f"Tier at index {tier_idx} in event '{event['title']}' must have a non-empty string 'name'")
            tier_name = tier["name"].strip()

            if tier_name.lower() in seen_tier_names_in_event:
                raise ValueError(f"Duplicate tier name '{tier_name}' in event '{event['title']}'")
            seen_tier_names_in_event.add(tier_name.lower())

            # Strict integer validations
            for int_field in ["price_paise", "capacity", "held", "sold"]:
                if int_field not in tier:
                    raise ValueError(f"Tier '{tier_name}' in event '{event['title']}' missing '{int_field}'")
                val = tier[int_field]
                if not is_strict_int(val):
                    raise ValueError(
                        f"Tier '{tier_name}' field '{int_field}' must be a strict JSON integer (got {type(val).__name__}: {val!r})"
                    )

            price_paise = tier["price_paise"]
            capacity = tier["capacity"]
            held = tier["held"]
            sold = tier["sold"]

            if price_paise < 0:
                raise ValueError(f"Negative price_paise ({price_paise}) in tier '{tier_name}'")
            if capacity <= 0:
                raise ValueError(f"Capacity must be positive (> 0), got {capacity} in tier '{tier_name}'")
            if held != 0:
                raise ValueError(f"Initial held counter must be 0, got {held} in tier '{tier_name}'")
            if sold != 0:
                raise ValueError(f"Initial sold counter must be 0, got {sold} in tier '{tier_name}'")

            validated_tiers.append({
                "id": tier_id,
                "name": tier_name,
                "price_paise": price_paise,
                "capacity": capacity,
                "held": held,
                "sold": sold,
            })

        validated_events.append({
            "id": event_id,
            "title": event["title"].strip(),
            "city": event["city"].strip(),
            "venue": event["venue"].strip(),
            "starts_at": starts_at,
            "description": event["description"].strip(),
            "status": event["status"],
            "category": category,
            "ticket_types": validated_tiers,
        })

    return validated_events


def are_datetimes_equal(dt1: datetime, dt2: datetime) -> bool:
    """Compare two datetimes normalized to UTC. Requires both datetimes to be timezone-aware."""
    if dt1.tzinfo is None or dt1.utcoffset() is None:
        raise ValueError(f"First datetime argument must be timezone-aware, got naive datetime: {dt1!r}")
    if dt2.tzinfo is None or dt2.utcoffset() is None:
        raise ValueError(f"Second datetime argument must be timezone-aware, got naive datetime: {dt2!r}")
    return dt1.astimezone(timezone.utc) == dt2.astimezone(timezone.utc)


def seed_database() -> Tuple[int, int, int, int]:
    """
    Idempotently seeds events and ticket tiers into PostgreSQL.
    Returns: (events_inserted, events_skipped, tiers_inserted, tiers_skipped)
    """
    seed_file_path = resolve_seed_path()
    print(f"Loading seed fixtures from: {seed_file_path}")

    with open(seed_file_path, "r", encoding="utf-8") as f:
        raw_data = json.load(f)

    validated_events = validate_seed_data(raw_data)
    print(f"Validated {len(validated_events)} events with {sum(len(e['ticket_types']) for e in validated_events)} tiers.")

    events_inserted = 0
    events_skipped = 0
    tiers_inserted = 0
    tiers_skipped = 0

    with SessionLocal() as session:
        try:
            with session.begin():
                for e_data in validated_events:
                    existing_event = session.get(Event, e_data["id"])

                    if existing_event is not None:
                        # Value comparison: ensure exact match across all fields
                        diffs = []
                        if existing_event.title != e_data["title"]:
                            diffs.append(f"title ('{existing_event.title}' != '{e_data['title']}')")
                        if existing_event.city != e_data["city"]:
                            diffs.append(f"city ('{existing_event.city}' != '{e_data['city']}')")
                        if existing_event.venue != e_data["venue"]:
                            diffs.append(f"venue ('{existing_event.venue}' != '{e_data['venue']}')")
                        if not are_datetimes_equal(existing_event.starts_at, e_data["starts_at"]):
                            diffs.append(f"starts_at ('{existing_event.starts_at}' != '{e_data['starts_at']}')")
                        if existing_event.description != e_data["description"]:
                            diffs.append(f"description ('{existing_event.description[:20]}...' != '{e_data['description'][:20]}...')")
                        if existing_event.status != e_data["status"]:
                            diffs.append(f"status ('{existing_event.status}' != '{e_data['status']}')")

                        if diffs:
                            raise ValueError(
                                f"Conflict on existing event ID {e_data['id']}: discrepancies in {', '.join(diffs)}. "
                                "Seed script will not silently overwrite existing records."
                            )

                        events_skipped += 1
                    else:
                        event_record = Event(
                            id=e_data["id"],
                            title=e_data["title"],
                            city=e_data["city"],
                            venue=e_data["venue"],
                            starts_at=e_data["starts_at"],
                            description=e_data["description"],
                            status=e_data["status"],
                            category=e_data.get("category", "Music & Concerts"),
                        )
                        session.add(event_record)
                        events_inserted += 1

                    # Process ticket tiers
                    for t_data in e_data["ticket_types"]:
                        existing_tier = session.get(TicketType, t_data["id"])

                        if existing_tier is not None:
                            diffs = []
                            if existing_tier.event_id != e_data["id"]:
                                diffs.append(f"event_id ('{existing_tier.event_id}' != '{e_data['id']}')")
                            if existing_tier.name != t_data["name"]:
                                diffs.append(f"name ('{existing_tier.name}' != '{t_data['name']}')")
                            if existing_tier.price_paise != t_data["price_paise"]:
                                diffs.append(f"price_paise ({existing_tier.price_paise} != {t_data['price_paise']})")
                            if existing_tier.capacity != t_data["capacity"]:
                                diffs.append(f"capacity ({existing_tier.capacity} != {t_data['capacity']})")
                            if existing_tier.held != t_data["held"]:
                                diffs.append(f"held ({existing_tier.held} != {t_data['held']})")
                            if existing_tier.sold != t_data["sold"]:
                                diffs.append(f"sold ({existing_tier.sold} != {t_data['sold']})")

                            if diffs:
                                raise ValueError(
                                    f"Conflict on existing ticket tier ID {t_data['id']}: discrepancies in {', '.join(diffs)}. "
                                    "Seed script will not silently overwrite existing records."
                                )

                            tiers_skipped += 1
                        else:
                            tier_record = TicketType(
                                id=t_data["id"],
                                event_id=e_data["id"],
                                name=t_data["name"],
                                price_paise=t_data["price_paise"],
                                capacity=t_data["capacity"],
                                held=t_data["held"],
                                sold=t_data["sold"],
                            )
                            session.add(tier_record)
                            tiers_inserted += 1

        except Exception as exc:
            print(f"ERROR: Transaction rolled back due to error: {exc}", file=sys.stderr)
            raise

    return events_inserted, events_skipped, tiers_inserted, tiers_skipped


if __name__ == "__main__":
    print("--- Spotly Seed Loader Starting ---")
    try:
        e_ins, e_skip, t_ins, t_skip = seed_database()
        print("--- Spotly Seed Loader Completed Successfully ---")
        print(f"Events:       {e_ins} inserted, {e_skip} skipped (already present)")
        print(f"Ticket Tiers: {t_ins} inserted, {t_skip} skipped (already present)")
    except Exception as e:
        print(f"FATAL: Seed execution failed: {e}", file=sys.stderr)
        sys.exit(1)

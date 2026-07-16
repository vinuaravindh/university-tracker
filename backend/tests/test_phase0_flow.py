"""End-to-end Phase 0 flow: URL → crawl → extract → persist → review → verify."""


def _create(client):
    resp = client.post("/universities", json={"official_url": "https://example-university.edu"})
    assert resp.status_code == 201
    return resp.json()


def _find_slot(profile, key):
    for group in profile["categories"]:
        for slot in group["fields"]:
            if slot["key"] == key:
                return slot
    raise AssertionError(f"slot {key} not found")


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_url_to_sourced_profile(client):
    data = _create(client)
    uni_id = data["university"]["id"]
    assert data["university"]["homepage_domain"] == "example-university.edu"

    run = client.get(f"/runs/{data['run_id']}").json()
    assert run["status"] == "succeeded", run["error"]

    profile = client.get(f"/universities/{uni_id}").json()

    # extracted facts arrive as unverified proposals with provenance
    slot = _find_slot(profile, "application_system")
    assert slot["fact"]["value"] == "Common App"
    assert slot["fact"]["verification_state"] == "unverified"
    assert slot["fact"]["sources"][0]["excerpt"] == "Apply via the Common App"
    assert slot["fact"]["sources"][0]["snapshot_id"] is not None

    # the no-citation fact was dropped (no excerpt => no fact) and never found
    # elsewhere → meal_plans stays a gap
    assert _find_slot(profile, "meal_plans")["fact"] is None

    # GAP-DRIVEN CRAWL: housing wasn't on the homepage; the agent followed the
    # "Housing & Residence" link and filled it from /housing
    housing = _find_slot(profile, "housing")
    assert housing["fact"] is not None
    assert housing["fact"]["value"] == "Guaranteed for first-years"
    assert "/housing" in housing["fact"]["sources"][0]["source_url"]

    # differing NUMERIC sources flag a conflict (tuition 32k vs 45k)
    tuition = _find_slot(profile, "tuition_international")
    assert tuition["fact"]["verification_state"] == "conflicting"
    assert len(tuition["fact"]["sources"]) == 2

    # AI RECONCILE: "research university" and "public research university" are
    # merged to the more complete value, not flagged as a conflict
    inst = _find_slot(profile, "institution_type")
    assert inst["fact"]["value"] == "public research university"
    assert inst["fact"]["verification_state"] == "unverified"

    # reconcile keeps prose agreement clean: country resolved, not conflicting
    country = _find_slot(profile, "country")
    assert country["fact"]["verification_state"] == "unverified"
    assert country["fact"]["value"] == "Testland"
    assert len(country["fact"]["sources"]) == 2


def test_verify_and_inbox(client):
    data = _create(client)
    uni_id = data["university"]["id"]
    profile = client.get(f"/universities/{uni_id}").json()
    fact = _find_slot(profile, "tuition_international")["fact"]

    inbox = client.get("/inbox").json()
    assert any(i["fact"]["id"] == fact["id"] for i in inbox)

    verified = client.post(f"/facts/{fact['id']}/verify").json()
    assert verified["verification_state"] == "verified"
    assert verified["verified_at"] is not None

    inbox = client.get("/inbox").json()
    assert not any(i["fact"]["id"] == fact["id"] for i in inbox)


def test_resolve_conflict(client):
    data = _create(client)
    profile = client.get(f"/universities/{data['university']['id']}").json()
    tuition = _find_slot(profile, "tuition_international")["fact"]
    assert tuition["verification_state"] == "conflicting"

    chosen = tuition["sources"][0]
    resolved = client.post(
        f"/facts/{tuition['id']}/resolve-conflict", json={"source_id": chosen["id"]}
    ).json()
    assert resolved["verification_state"] == "verified"
    assert resolved["value"] == chosen["extracted_value"]


def test_manual_field_and_edit(client):
    data = _create(client)
    uni_id = data["university"]["id"]

    created = client.post(
        f"/universities/{uni_id}/facts",
        json={"label": "Co-op program", "value": "Yes, 12-month placements", "category": "Academics"},
    )
    assert created.status_code == 201
    assert created.json()["verification_state"] == "verified"

    fact = created.json()
    edited = client.patch(f"/facts/{fact['id']}", json={"value": "Yes — 12–16 month placements"})
    assert edited.json()["value"] == "Yes — 12–16 month placements"

    # duplicate manual add is rejected
    dup = client.post(
        f"/universities/{uni_id}/facts",
        json={"field_key": "co-op_program", "value": "x"},
    )
    assert dup.status_code in (409, 201)  # slug differs; ensure explicit dup check below
    dup2 = client.post(
        f"/universities/{uni_id}/facts",
        json={"label": "Co-op program", "value": "x"},
    )
    assert dup2.status_code == 409


def test_notes_stream(client):
    data = _create(client)
    uni_id = data["university"]["id"]

    note = client.post(
        f"/universities/{uni_id}/notes",
        json={"body": "Campus felt isolated on virtual tour"},
    ).json()
    q = client.post(
        f"/universities/{uni_id}/notes",
        json={"body": "Ask about airport shuttle", "kind": "question"},
    ).json()
    assert q["kind"] == "question"

    notes = client.get(f"/universities/{uni_id}/notes").json()
    assert len(notes) == 2

    client.patch(f"/notes/{note['id']}", json={"body": "updated"})
    assert client.delete(f"/notes/{q['id']}").status_code == 204
    assert len(client.get(f"/universities/{uni_id}/notes").json()) == 1


def test_dashboard_and_stage(client):
    data = _create(client)
    uni_id = data["university"]["id"]

    listing = client.get("/universities").json()
    assert listing[0]["id"] == uni_id
    assert listing[0]["facts_total"] > 0
    assert listing[0]["facts_unverified"] > 0

    updated = client.patch(
        f"/universities/{uni_id}", json={"pipeline_stage": "shortlisted", "tags": ["target"]}
    ).json()
    assert updated["pipeline_stage"] == "shortlisted"
    assert updated["tags"] == ["target"]

    assert client.delete(f"/universities/{uni_id}").status_code == 204
    assert client.get(f"/universities/{uni_id}").status_code == 404


def test_ask_flow(client):
    data = _create(client)
    uni_id = data["university"]["id"]

    resp = client.post(f"/universities/{uni_id}/ask", json={"question": "Is there an airport shuttle?"})
    assert resp.status_code == 202
    run = client.get(f"/runs/{resp.json()['id']}").json()
    # FakeLLM has no canned answer for the ask key, so the run succeeds with 1 unfilled field
    assert run["status"] == "succeeded"
    runs = client.get(f"/universities/{uni_id}/runs").json()
    assert {r["trigger"] for r in runs} == {"initial_crawl", "ask"}

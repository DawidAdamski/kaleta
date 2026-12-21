# SPDX-License-Identifier: AGPL-3.0-or-later
"""Integration tests for /api/v1/institutions."""

from __future__ import annotations

from httpx import AsyncClient

from tests.integration.conftest import INSTITUTION_PAYLOAD, create_institution


class TestListInstitutions:
    async def test_list_empty(self, api_client: AsyncClient):
        resp = await api_client.get("/api/v1/institutions/")
        assert resp.status_code == 200
        assert resp.json() == []

    async def test_list_returns_created_institutions(self, api_client: AsyncClient):
        created = await create_institution(api_client)
        resp = await api_client.get("/api/v1/institutions/")
        assert resp.status_code == 200
        ids = [item["id"] for item in resp.json()]
        assert created["id"] in ids


class TestCreateInstitution:
    async def test_create_returns_201_with_schema_fields(self, api_client: AsyncClient):
        """Covers: KAL-INS-001"""
        resp = await api_client.post("/api/v1/institutions/", json=INSTITUTION_PAYLOAD)
        assert resp.status_code == 201
        body = resp.json()
        assert body["id"] is not None
        assert body["name"] == INSTITUTION_PAYLOAD["name"]
        assert body["type"] == INSTITUTION_PAYLOAD["type"]
        assert "created_at" in body
        assert "updated_at" in body

    async def test_create_missing_name_returns_422(self, api_client: AsyncClient):
        """Covers: KAL-INS-006"""
        resp = await api_client.post("/api/v1/institutions/", json={"type": "bank"})
        assert resp.status_code == 422

    async def test_a_blank_name_is_refused_at_its_field(self, api_client: AsyncClient):
        """Covers: KAL-INS-006"""
        resp = await api_client.post("/api/v1/institutions/", json={"name": "  "})
        assert resp.status_code == 422
        error = resp.json()["error"]
        assert (error["field"], error["message_key"]) == ("name", "institutions.name_required")

    async def test_a_name_that_exists_is_a_409_at_its_field(self, api_client: AsyncClient):
        """Covers: KAL-INS-007 — also with space around it, but in other letters it is new."""
        await api_client.post("/api/v1/institutions/", json={"name": "mBank"})
        resp = await api_client.post("/api/v1/institutions/", json={"name": " mBank "})
        assert resp.status_code == 409
        error = resp.json()["error"]
        assert (error["field"], error["message_key"], error["params"]) == (
            "name",
            "errors.institution.name_taken",
            {"name": "mBank"},
        )
        other = await api_client.post("/api/v1/institutions/", json={"name": "MBANK"})
        assert other.status_code == 201
        listed = (await api_client.get("/api/v1/institutions/")).json()
        assert sorted(item["name"] for item in listed) == ["MBANK", "mBank"]

    async def test_texts_are_stripped_and_blank_ones_are_null(self, api_client: AsyncClient):
        resp = await api_client.post(
            "/api/v1/institutions/",
            json={"name": " mBank ", "website": " ", "description": "", "color": " "},
        )
        body = resp.json()
        assert (body["name"], body["website"], body["description"], body["color"]) == (
            "mBank",
            None,
            None,
            None,
        )


class TestGetInstitution:
    async def test_get_by_id_returns_200(self, api_client: AsyncClient):
        created = await create_institution(api_client)
        resp = await api_client.get(f"/api/v1/institutions/{created['id']}")
        assert resp.status_code == 200
        assert resp.json()["id"] == created["id"]

    async def test_get_nonexistent_returns_404(self, api_client: AsyncClient):
        resp = await api_client.get("/api/v1/institutions/999")
        assert resp.status_code == 404
        assert resp.json()["error"]["message"] == "Institution not found"

    async def test_get_invalid_id_returns_422(self, api_client: AsyncClient):
        resp = await api_client.get("/api/v1/institutions/not-an-id")
        assert resp.status_code == 422


class TestUpdateInstitution:
    async def test_update_returns_200(self, api_client: AsyncClient):
        """Covers: KAL-INS-003"""
        created = await create_institution(api_client)
        resp = await api_client.put(
            f"/api/v1/institutions/{created['id']}", json={"name": "Updated Bank"}
        )
        assert resp.status_code == 200
        assert resp.json()["name"] == "Updated Bank"

    async def test_update_empty_name_returns_422(self, api_client: AsyncClient):
        created = await create_institution(api_client)
        resp = await api_client.put(f"/api/v1/institutions/{created['id']}", json={"name": ""})
        assert resp.status_code == 422

    async def test_rename_to_a_name_that_exists_is_a_409(self, api_client: AsyncClient):
        """Covers: KAL-INS-007"""
        await api_client.post("/api/v1/institutions/", json={"name": "mBank"})
        created = await create_institution(api_client)
        url = f"/api/v1/institutions/{created['id']}"
        resp = await api_client.put(url, json={"name": "mBank", "description": "New"})
        assert resp.status_code == 409
        assert resp.json()["error"]["field"] == "name"
        assert (await api_client.get(url)).json() == created
        # Its own name is not somebody else's.
        assert (await api_client.put(url, json={"name": created["name"]})).status_code == 200

    async def test_a_name_too_long_is_refused_in_words_of_ours(self, api_client: AsyncClient):
        created = await create_institution(api_client)
        resp = await api_client.put(
            f"/api/v1/institutions/{created['id']}", json={"name": "x" * 101}
        )
        assert resp.status_code == 422
        error = resp.json()["error"]
        assert (error["field"], error["message_key"], error["params"]) == (
            "name",
            "errors.field.too_long",
            {"max_length": "100"},
        )

    async def test_the_type_cannot_be_taken_away(self, api_client: AsyncClient):
        created = await create_institution(api_client)
        resp = await api_client.put(f"/api/v1/institutions/{created['id']}", json={"type": None})
        assert resp.status_code == 422
        assert resp.json()["error"]["field"] == "type"

    async def test_update_nonexistent_returns_404(self, api_client: AsyncClient):
        resp = await api_client.put("/api/v1/institutions/999", json={"name": "Ghost"})
        assert resp.status_code == 404
        assert resp.json()["error"]["message"] == "Institution not found"


class TestDeleteInstitution:
    async def test_delete_returns_204(self, api_client: AsyncClient):
        """Covers: KAL-INS-004"""
        created = await create_institution(api_client)
        resp = await api_client.delete(f"/api/v1/institutions/{created['id']}")
        assert resp.status_code == 204
        assert resp.content == b""

    async def test_delete_nonexistent_returns_404(self, api_client: AsyncClient):
        resp = await api_client.delete("/api/v1/institutions/999")
        assert resp.status_code == 404
        assert resp.json()["error"]["message"] == "Institution not found"

    async def test_delete_invalid_id_returns_422(self, api_client: AsyncClient):
        resp = await api_client.delete("/api/v1/institutions/not-an-id")
        assert resp.status_code == 422

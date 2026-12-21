from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"


class StrictInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)


class PairChallenge(StrictInput):
    purpose: Literal["pair"]
    public_key: str = Field(pattern=r"^04[0-9a-f]{128}$")


class DeviceChallenge(StrictInput):
    purpose: Literal["authenticate"]
    device_id: UUID


challenge_input = TypeAdapter(PairChallenge | DeviceChallenge)


class CheckBody(StrictInput):
    """Apenas um objeto JSON vazio é aceito quando há corpo."""


class Proof(StrictInput):
    device_id: str = Field(max_length=36)
    challenge: str = Field(pattern=r"^[0-9a-f]{64}$")
    signature: str = Field(pattern=r"^[0-9a-f]{2,144}$", repr=False)


class PairProof(Proof):
    public_key: str = Field(pattern=r"^04[0-9a-f]{128}$")


class ChatRequest(StrictInput):
    request_id: UUID
    message: str


class ChatResponse(StrictInput):
    response: str

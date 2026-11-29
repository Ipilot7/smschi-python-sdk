"""Public wire dictionaries with validated integer DTO fields normalized to int.

Integer-valued JSON numbers (including 1.0) become Python int only for Message
attempts/parts, Sim limits and usage, Device battery and nested Sims, and Tariff
numeric fields. Nullable values stay None; timestamps stay strings. Unknown
fields and all other wire values, keys, and dict/list shapes are preserved.
"""
from typing import Literal, TypedDict

MessageStatus = Literal['queued','dispatched','sent','delivered','failed']
MessageSource = Literal['dashboard','api','autoreply']

# Functional syntax permits the Python keyword used by the wire contract.
_OptionalInput = TypedDict('_OptionalInput', {'simId': str | None, 'deviceId': str | None, 'from': str | None}, total=False)
class SendSmsInput(_OptionalInput):
    to: str
    body: str

class AcceptedMessage(TypedDict):
    id: str
    to: str
    status: MessageStatus
    simId: str | None
    deviceId: str | None

class SendSmsResponse(TypedDict):
    messages: list[AcceptedMessage]

class Message(AcceptedMessage):
    body: str
    source: MessageSource
    simPhoneNumber: str | None
    requestedSimId: str | None
    requestedDeviceId: str | None
    requestedFrom: str | None
    apiKeyId: str | None
    attempts: int
    error: str | None
    lastError: str | None
    parts: int | None
    createdAt: str
    dispatchedAt: str | None
    sentAt: str | None
    deliveredAt: str | None
    failedAt: str | None

class SimUsage(TypedDict):
    hour: int
    day: int

class Sim(TypedDict):
    id: str
    phoneNumber: str | None
    carrier: str
    label: str | None
    deviceId: str
    deviceName: str
    online: bool
    enabled: bool
    available: bool
    hourlyLimit: int
    dailyLimit: int
    usage: SimUsage

SIM = Sim

class Device(TypedDict):
    id: str
    name: str
    status: Literal['online','offline']
    battery: int | None
    sims: list[Sim]

class LocalizedText(TypedDict):
    uz: str
    ru: str

class Tariff(TypedDict):
    id: str
    code: str
    name: LocalizedText
    description: LocalizedText
    price: int
    durationDays: int
    includedSegments: int
    maxPhones: int
    overageRate: int
    sortOrder: int
    isTrial: bool
    isPayg: bool

class TariffListResponse(TypedDict):
    items: list[Tariff]

class RateLimit(TypedDict):
    limit: int | None
    remaining: int | None

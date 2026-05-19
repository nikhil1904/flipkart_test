from enum import Enum


class Status(Enum):
    ALLOWED = "ALLOWED"
    THROTTLED = "THROTTLED"


class Scopes(Enum):
    GLOBAL = "GLOBAL"
    PER_KEY = "PER_KEY"
    PER_IP = "PER_IP"
    PER_USER = "PER_USER"


class StrategyType(Enum):
    SLIDING_WINDOW = "SLIDING_WINDOW"
    FIXED_WINDOW = "FIXED_WINDOW"
    TOKEN_BUCKET = "TOKEN_BUCKET"


class Mode(Enum):
    NON_BLOCKING = "NON_BLOCKING"
    BLOCKING = "BLOCKING"


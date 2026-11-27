"""SMS senders (specs/backend/09_notifications_messages.md). No provider yet: LogSmsSender writes a
masked number and the template key to the log (never the text); LiveSmsSender refuses until a
provider step exists."""
import logging

log = logging.getLogger("dcab.sms")


class NotConfigured(Exception):
    pass


def mask_phone(number: str) -> str:
    n = number or ""
    return n[:5] + "*****" + n[-3:] if len(n) > 9 else "*" * len(n)  # +8801*****678


class SmsSender:
    def send(self, *, to: str, text: str, template_key: str) -> str:
        raise NotImplementedError


class LogSmsSender(SmsSender):
    def send(self, *, to: str, text: str, template_key: str) -> str:
        log.info(f"sms to {mask_phone(to)}: {template_key}")
        return "log"


class LiveSmsSender(SmsSender):
    def send(self, *, to: str, text: str, template_key: str) -> str:
        raise NotConfigured("no SMS provider is connected yet")


def sender(mode: str) -> SmsSender | None:
    return {"log": LogSmsSender(), "live": LiveSmsSender()}.get(mode)

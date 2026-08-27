from dataclasses import dataclass
from typing import Any, Dict


ALLOWED_TICKET_TYPES = {
    "Incident",
    "Request",
    "Change",
}


@dataclass
class TicketDecision:
    draft_id: str
    ticket_type: str
    service: str
    category: str
    asset: str
    security_ticket: bool
    priority: int
    type: str
    assignee: str

    @classmethod
    def from_dict(
        cls,
        data: Dict[str, Any],
    ) -> "TicketDecision":

        required = [
            "draft_id",
            "ticket_type",
            "service",
            "category",
            "asset",
            "security_ticket",
            "priority",
            "type",
            "assignee",
        ]

        missing = [
            key
            for key in required
            if key not in data
        ]

        if missing:
            raise ValueError(
                "Nedostaju polja: "
                + ", ".join(missing)
            )

        draft_id = str(
            data["draft_id"]
        ).strip()

        if not draft_id:
            raise ValueError(
                "draft_id ne smije biti prazan."
            )

        ticket_type = str(
            data["ticket_type"]
        ).strip()

        if ticket_type not in ALLOWED_TICKET_TYPES:
            raise ValueError(
                f"Neispravan ticket_type: {ticket_type}"
            )

        service = str(
            data["service"]
        ).strip()

        category = str(
            data["category"]
        ).strip()

        asset = str(
            data["asset"]
        ).strip()

        type_value = str(
            data["type"]
        ).strip()

        assignee = str(
            data["assignee"]
        ).strip()

        for field_name, value in [
            ("service", service),
            ("category", category),
            ("asset", asset),
            ("type", type_value),
            ("assignee", assignee),
        ]:
            if not value:
                raise ValueError(
                    f"{field_name} ne smije biti prazan."
                )

        security_ticket = data[
            "security_ticket"
        ]

        if not isinstance(
            security_ticket,
            bool,
        ):
            raise ValueError(
                "security_ticket mora biti true/false."
            )

        try:
            priority = int(
                data["priority"]
            )
        except Exception:
            raise ValueError(
                "priority mora biti broj."
            )

        if priority not in {
            1,
            2,
            3,
            4,
            5,
        }:
            raise ValueError(
                "priority mora biti između 1 i 5."
            )

        return cls(
            draft_id=draft_id,
            ticket_type=ticket_type,
            service=service,
            category=category,
            asset=asset,
            security_ticket=security_ticket,
            priority=priority,
            type=type_value,
            assignee=assignee,
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "draft_id": self.draft_id,
            "ticket_type": self.ticket_type,
            "service": self.service,
            "category": self.category,
            "asset": self.asset,
            "security_ticket": self.security_ticket,
            "priority": self.priority,
            "type": self.type,
            "assignee": self.assignee,
        }
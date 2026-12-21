from typing import Annotated

from pydantic import Field

from shopware_api_client.base import AdminModel, AdminEndpoint
from shopware_api_client.endpoints.base_fields import IdField, Owned, RefersTo
from shopware_api_client.endpoints.relations import ForeignRelation, ManyRelation
from shopware_api_client.models.state_machine_state import StateMachineStateBase


class StateMachineState(StateMachineStateBase, AdminModel["StateMachineStateEndpoint"]):
    state_machine_id: Annotated[IdField, RefersTo("state_machine")]
    state_machine: ForeignRelation["StateMachine"] = Field(default=...)
    from_state_machine_transitions: Annotated[ManyRelation["StateMachineTransition"], Owned("from_state_id")] = Field(
        default=...
    )
    to_state_machine_transitions: Annotated[ManyRelation["StateMachineTransition"], Owned("to_state_id")] = Field(
        default=...
    )
    order_transactions: Annotated[ManyRelation["OrderTransaction"], Owned("state_id")] = Field(default=...)
    order_deliveries: Annotated[ManyRelation["OrderDelivery"], Owned("state_id")] = Field(default=...)
    orders: Annotated[ManyRelation["Order"], Owned("state_id")] = Field(default=...)
    order_transaction_captures: Annotated[ManyRelation["OrderTransactionCapture"], Owned("state_id")] = Field(
        default=...
    )
    order_transaction_capture_refunds: Annotated[ManyRelation["OrderTransactionCaptureRefund"], Owned("state_id")] = (
        Field(default=...)
    )
    to_state_machine_history_entries: Annotated[ManyRelation["StateMachineHistory"], Owned("to_state_id")] = Field(
        default=...
    )
    from_state_machine_history_entries: Annotated[ManyRelation["StateMachineHistory"], Owned("from_state_id")] = Field(
        default=...
    )


class StateMachineStateEndpoint(AdminEndpoint[StateMachineState]):
    name = "state_machine_state"
    path = "/state-machine-state"
    model_class = StateMachineState


from .order import Order  # noqa: E402
from .order_delivery import OrderDelivery  # noqa: E402
from .order_transaction import OrderTransaction  # noqa: E402
from .order_transaction_capture import OrderTransactionCapture  # noqa: E402
from .order_transaction_capture_refund import OrderTransactionCaptureRefund  # noqa: E402
from .state_machine import StateMachine  # noqa: E402
from .state_machine_history import StateMachineHistory  # noqa: E402
from .state_machine_transition import StateMachineTransition  # noqa: E402

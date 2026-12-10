from typing import Callable, Mapping, Optional

from ru.hse.IAccountDataSource import IAccountDataSource
from ru.hse.OperationResponse import OperationResponse

StorageRequest = Callable[[IAccountDataSource, int], OperationResponse]

_WITHDRAW_ERRORS: Mapping[int, OperationResponse] = {
    OperationResponse.CONNECTION_ERROR: OperationResponse.CONNECTION_ERROR_RESPONSE,
    OperationResponse.INCORRECT_SESSION: OperationResponse.INCORRECT_SESSION_RESPONSE,
    OperationResponse.NOT_LOGGED: OperationResponse.NOT_LOGGED_RESPONSE,
}
_DEPOSIT_ERRORS: Mapping[int, OperationResponse] = {
    OperationResponse.CONNECTION_ERROR: OperationResponse.CONNECTION_ERROR_RESPONSE,
    OperationResponse.NOT_LOGGED: OperationResponse.NOT_LOGGED_RESPONSE,
}
_BALANCE_ERRORS: Mapping[int, OperationResponse] = {
    OperationResponse.CONNECTION_ERROR: OperationResponse.CONNECTION_ERROR_RESPONSE,
    OperationResponse.NOT_LOGGED: OperationResponse.NOT_LOGGED_RESPONSE,
    OperationResponse.INCORRECT_SESSION: OperationResponse.INCORRECT_SESSION_RESPONSE,
}

_SUCCEED_ONLY = frozenset({OperationResponse.SUCCEED})
_SUCCEED_OR_NO_MONEY = frozenset(
    {OperationResponse.SUCCEED, OperationResponse.NO_MONEY}
)


class Account:
    def __init__(self, login: str) -> None:
        self.storage: Optional[IAccountDataSource] = None
        self.login = login
        self.active_session: Optional[int] = None

    def get_login(self) -> str:
        return self.login

    def get_active_session(self) -> Optional[int]:
        return self.active_session

    def withdraw(self, amount: float) -> OperationResponse:
        return self._execute(
            lambda storage, session: storage.withdraw(self.login, session, amount),
            _WITHDRAW_ERRORS,
            _SUCCEED_OR_NO_MONEY,
        )

    def deposit(self, amount: float) -> OperationResponse:
        return self._execute(
            lambda storage, session: storage.deposit(self.login, session, amount),
            _DEPOSIT_ERRORS,
            _SUCCEED_ONLY,
        )

    def get_balance(self) -> OperationResponse:
        return self._execute(
            lambda storage, session: storage.get_balance(self.login, session),
            _BALANCE_ERRORS,
            _SUCCEED_ONLY,
        )

    def init_data_storage(self, accounts_data: IAccountDataSource) -> None:
        self.storage = accounts_data

    def _execute(
        self,
        request: StorageRequest,
        known_errors: Mapping[int, OperationResponse],
        balance_codes: frozenset[int],
    ) -> OperationResponse:
        if self.storage is None:
            return OperationResponse.CONNECTION_ERROR_RESPONSE
        if self.active_session is None:
            return OperationResponse.NOT_LOGGED_RESPONSE

        response = request(self.storage, self.active_session)
        return self._translate(response, known_errors, balance_codes)

    @staticmethod
    def _translate(
        response: OperationResponse,
        known_errors: Mapping[int, OperationResponse],
        balance_codes: frozenset[int],
    ) -> OperationResponse:
        if response.code == OperationResponse.UNDEFINED_ERROR:
            return response

        known_error = known_errors.get(response.code)
        if known_error is not None:
            return known_error

        if response.code in balance_codes and isinstance(response.body, float):
            return OperationResponse(response.code, response.body)

        return OperationResponse(OperationResponse.INCORRECT_RESPONSE, response)

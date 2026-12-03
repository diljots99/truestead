from pfm.common.problems import Problem


class NotYourLoan(Problem):
    status = 403
    code = "owner_only"
    title = "Only the household owner can do this"


class LoanNotAllowed(Problem):
    status = 409
    code = "loan_rule"
    title = "That can't be done to this loan"


class InputsUnknown(Problem):
    status = 422
    code = "inputs_unknown"
    title = "There isn't enough recorded to work this out"

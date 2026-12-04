from pfm.common.problems import Problem


class Invalid(Problem):
    status = 422
    code = "invalid_forecast_request"
    title = "That doesn't look right"


class LimitReached(Problem):
    status = 422
    code = "forecast_limit_reached"
    title = "Limit reached"


class NoForecastYet(Problem):
    status = 404
    code = "no_forecast_yet"
    title = "No forecast has been computed yet"


class RateLimited(Problem):
    status = 429
    code = "forecast_rate_limited"
    title = "Too many refreshes"

from pfm.common.problems import Problem


class NotYourAsset(Problem):
    status = 403
    code = "owner_only"
    title = "Only the household owner can do this"


class GoldBelongsInInvestments(Problem):
    code = "gold_belongs_in_investments"
    title = "Gold and silver jewellery belongs in investments"

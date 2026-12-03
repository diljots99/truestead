# F05 synthetic fixtures

Everything here is invented. `pfm.categorisation.infrastructure.synthetic.generate_month` builds a
month of about 300 lines over 8 accounts with the category a person would choose for each line (the
oracle). `manage.py load_f05_fixtures` posts it into a household and `f05_accuracy_report` measures
how much of it the engine categorised by itself.

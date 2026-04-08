from app import db
from app.models import SubsCriptionPlan
def init_data():
  if SubsCriptionPlan.query.count() == 0:
      plans = [
          SubsCriptionPlan(plan='Week', days=30, cost=0),
          SubsCriptionPlan(plan='Month', days=30, cost=100),
          SubsCriptionPlan(plan='6 Month', days=180, cost=600),
          SubsCriptionPlan(plan='Year', days=365, cost=1000),
      ]
      
      for doctor in plans:
          db.session.add(doctor)
      
      db.session.commit()
      print('-----------------------data initialize---------------------')
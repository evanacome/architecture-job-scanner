"""Regression tests using synthetic descriptions only."""
import unittest
import datetime as dt
from scanner import scan as s

def job(text='',role='Architectural Designer',city='New York',**kw):
    return s.make('Example',city,role,'https://example.org/job',text,**kw)

class Rules(unittest.TestCase):
    def test_pay(self):
        self.assertEqual(job('Base salary is $50,000–$69,000')['group'],'full')
        self.assertEqual(job('Base salary is $45,000–$65,000')['group'],'verify')
        self.assertEqual(job('Base salary up to $65,000')['group'],'verify')
        self.assertEqual(job('Salary $35,000–$49,000 annually')['group'],'excluded')
        self.assertEqual(job('Salary $49k to $72k annually')['group'],'verify')
        self.assertEqual(job()['group'],'verify')
    def test_eligibility(self):
        self.assertEqual(job('Fluent in both written and spoken English and Mandarin.',city='Shanghai')['group'],'excluded')
        self.assertEqual(job('Must have a valid work visa.',city='Tokyo')['group'],'excluded')
        self.assertEqual(job('Salary $64,000–$72,000. Typically 0-3 years of experience')['group'],'full')
        self.assertEqual(job('Salary $64,000–$72,000. 3 or more years of related experience')['group'],'verify')
        self.assertEqual(job('Salary $64,000–$72,000. 3+ years of experience',city='Charlotte')['group'],'verify')
        self.assertEqual(s.region('Charlotte, North Carolina'),s.US)
        self.assertEqual(job('Rhino and Revit')['track'],'Architecture')
        self.assertEqual(job('Rhino and Grasshopper')['track'],'Uses computation')
        self.assertEqual(job('Rhino',role='Computational Designer')['track'],'Computation')
    def test_paid_conversion_only(self):
        title='Summer 2027 Design Intern'
        for city in ('Shanghai','Charlotte','Seoul'):
            for text in ['Paid internship.', 'Paid internship. Interns work full time.',
                         'Unpaid internship. Interns may receive a full-time offer.',
                         'Paid internship. Former interns have received full-time jobs.',
                         'Paid internship. Interns will not receive a full-time offer.',
                         'Paid internship. Potential for a program extension.',
                         'Paid internship. Networking opportunities and professional development.']:
                self.assertEqual(job(text,title,city)['group'],'filtered',text)
            good='Paid internship. Successful interns may receive a full-time offer after graduation.'
            self.assertEqual(job(good,title,city)['group'],'conversion')
            self.assertEqual(job(good,'Intern',city)['group'],'filtered')
            self.assertEqual(job(good,title,city,timingIssue=True)['group'],'filtered')
    def test_posting_date(self):
        for days,expected in [(0,True),(14,True),(30,True),(31,False),(160,False),(-2,False)]:
            date=(dt.date.fromisoformat(s.TODAY)-dt.timedelta(days=days)).isoformat()
            self.assertEqual(s.recent(job(posted=date,edited=s.TODAY)),expected)
        self.assertFalse(s.recent(job(posted='',edited=s.TODAY)))
        self.assertFalse(s.recent(job(posted=s.TODAY,stale=True)))
        self.assertEqual(job(deadline='2001-01-01')['group'],'expired')
    def test_hiring_activity(self):
        self.assertEqual(job('There is no immediate need for this position.',posted=s.TODAY)['group'],'excluded')
        self.assertEqual(job('We are not currently hiring.',posted=s.TODAY)['group'],'excluded')
        self.assertEqual(job(role='Architectural Designer - Talent Pool',posted=s.TODAY)['group'],'excluded')
        self.assertTrue(job('We are currently reviewing applications.').get('signal'))
        self.assertTrue(job('We are actively interviewing candidates.').get('signal'))
        self.assertFalse(job('The company has an interview process.').get('signal'))
    def test_recheck_schedule(self):
        today=dt.date.fromisoformat(s.TODAY)
        for token in ('abcd123','001afe7'):
            self.assertTrue(s.reuse_check(s.TODAY,token))
            self.assertFalse(s.reuse_check(None,token))
            self.assertFalse(s.reuse_check((today-dt.timedelta(days=7)).isoformat(),token))
            self.assertFalse(s.reuse_check((today+dt.timedelta(days=1)).isoformat(),token))
if __name__=='__main__':unittest.main()

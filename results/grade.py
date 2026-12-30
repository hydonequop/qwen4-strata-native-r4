"""Offline scoring. No shell, filesystem DB or Python execution for model outputs."""
from pathlib import Path
import re,sqlite3,json,statistics
from contextlib import closing
from parity import verify

E=Path('evidence')
groups={'中文状态':['zh_state','zh_again'],'SQLite':['sqlite','sql_again'],'改名':['rename','rename_again'],
        'Python':['ceil'],'时间':['issue'],'折扣':['reason_cost'],'工具链':['lookup','status','resolve'],
        '会话':['find','restore'],'视觉':['colors']}

def sql_correct(text):
    if not re.match(r'(?i)^select\s',text) or len(text)>1400:return False
    def auth(op,t,col,*args):
        ok=(op==sqlite3.SQLITE_SELECT or (op==sqlite3.SQLITE_READ and t in ('users','orders')) or
            (op==sqlite3.SQLITE_FUNCTION and col in ('ifnull','coalesce','sum','total','iif')))
        return sqlite3.SQLITE_OK if ok else sqlite3.SQLITE_DENY
    try:
        for orders,expect in [
            ([],[(1,0),(2,0),(3,0),(4,0)]),
            ([(3,'pending',10),(2,'paid',3),(1,'paid',7),(2,'paid',4),(9,'paid',100)],
             [(1,7),(2,7),(3,0),(4,0)]),
            ([(1,'paid',-1),(2,'paid',5),(3,'paid',3),(3,'paid',3),(4,'unpaid',8),(1,'refund',80)],
             [(3,6),(2,5),(4,0),(1,-1)])]:
            with closing(sqlite3.connect(':memory:')) as db:
                db.executescript('PRAGMA temp_store=MEMORY; CREATE TABLE users(id INTEGER PRIMARY KEY); INSERT INTO users VALUES(4),(3),(2),(1); CREATE TABLE orders(uid INTEGER,status TEXT,amount INTEGER);')
                db.executemany('INSERT INTO orders VALUES(?,?,?)',orders)
                db.execute('PRAGMA query_only=ON')
                db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH,16384)
                db.setlimit(sqlite3.SQLITE_LIMIT_EXPR_DEPTH,40)
                db.set_authorizer(auth)
                db.set_progress_handler(lambda:1,50000)
                if db.execute(text).fetchmany(5)!=expect:return False
        return True
    except (sqlite3.Error,ValueError,OverflowError):return False

def check(d,r):
    t=r['task']; text=r['output'].strip()
    if t in ('lookup','status'):
        try:
            tool,=r['tools']
            fn=tool['function']
            expected=('find_build',{'branch':'fix/clock'}) if t=='lookup' else ('read_status',{'build_id':'B-9182'})
            return r['finish']=='tool_calls' and (fn['name'],json.loads(fn['arguments']))==expected
        except (KeyError,ValueError,TypeError):return False
    if r['finish']!='stop':return False
    if t=='ceil':return verify(text)
    if t in ('sqlite','sql_again'):return sql_correct(text)
    if t in ('rename','rename_again'):return text==(d/'expected.txt').read_text(encoding='utf8').strip()
    if t=='colors':return text.lower()=='blue yellow red green'
    return text==dict(math='1776',zh_state='C,A',zh_again='C,A',reason_state='C,A',issue='05-09 01:25',reason_cost='300',
                      resolve='test_midnight_carry',find='FIR-7132',restore='SUN-2916')[t]

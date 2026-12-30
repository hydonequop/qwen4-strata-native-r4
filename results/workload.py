"""A compact local coding-agent workload. Tools serve only hard-coded data."""
import io,json,base64
from PIL import Image

def user(text):return {'role':'user','content':text}
def fn(name,desc,field):
    return dict(type='function',function=dict(name=name,description=desc,parameters=dict(
        type='object',properties={field:{'type':'string'}},required=[field],additionalProperties=False)))

def calls(msg):
    try:
        tool,=msg['tool_calls']
        f=tool['function']
        return (f['name'],json.loads(f['arguments']))
    except (ValueError,KeyError,TypeError):return None

def state_question():
    return '值班系统按到达顺序记录状态。14:08 A失败，14:10 B失败，14:11 A恢复，14:13 C失败，14:16 B恢复，14:18 A再次失败。只返回仍在失败的设备，按最近一次失败时间升序，用英文逗号分隔，不加空格，不要解释。'

def evaluate(ask,vision,out):
    src='\n'.join(f'def read_{i}(db):\n    return db.fetch("key_{i}", timeout=30)' for i in range(10))
    (out/'expected.txt').write_text(src.replace('read_7(', 'read_seven('),encoding='utf8')
    edit='Rewrite exactly except rename read_7 to read_seven. Begin with def, no fences or comments.\n'+src
    zh=state_question()
    sql=('For SQLite tables users(id INTEGER PRIMARY KEY), orders(uid INTEGER, status TEXT, amount INTEGER), '
         'write a SELECT returning each user id and the sum of paid amounts (status exactly paid), including users without any paid orders as 0. '
         'Sort by sum descending then id ascending. Output only SQL starting with SELECT. No markdown.')
    py=('Return the complete definition of ceil_div(n, d) in Python, for signed integer n and positive integer d. '
        'Use a single return statement, names n and d, integer literals and only + - // and parentheses. '
        'Start with def and stop after the return line. No markdown or explanation.')
    ask('zh_state',zh,48,stream=True)
    ask('sqlite',sql,192,stream=True)
    ask('rename',edit,384,stream=True)
    ask('ceil',py,160,stream=True)
    ask('issue','A test started at 23:47 UTC on May 8 and ran for 98 minutes. Give the end timestamp as MM-DD HH:MM only.',48)
    ask('reason_cost','一件商品先降价20%，再涨价15%，最终售价为276元。求原价，只输出整数，不要单位。',384,'high')
    tools=[fn('find_build','Resolve a branch to its most recent build ID.','branch'),
           fn('read_status','Get the result for an exact build ID.','build_id')]
    history=[user('Use find_build for branch fix/clock, then read_status with the returned build ID. After both tools, reply with only the failed test name, without punctuation.')]
    for task,reply in [('lookup',{'build_id':'B-9182'}),('status',{'failed_test':'test_midnight_carry','passed':17})]:
        msg=ask(task,history,96,tools=tools)
        if not calls(msg):break
        history.extend([msg,dict(role='tool',tool_call_id=msg['tool_calls'][0]['id'],content=json.dumps(reply))])
    else:ask('resolve',history,80,tools=tools)
    # Both A and B are complete and distinct histories. The follow-up repeats A's prefix.
    rows=['%04d: service-%d, rack=%d, version=%d'%(i,i%8,(i*53)%101,i%13) for i in range(86)]
    rows[12]+=', ticket=SUN-2916'
    rows[65]+=', ticket=FIR-7132'
    history=[user('Inventory\n'+'\n'.join(rows)+'\nOutput only the ticket on row 0065. No punctuation.')]
    a=ask('find',history,40)
    ask('rename_again',edit,384,stream=True)
    ask('restore',history+[dict(role='assistant',content=a['content']),user('Now give just the ticket from row 0012.')],40)
    ask('zh_again',zh,48,stream=True)
    ask('sql_again',sql,192,stream=True)
    if vision:
        canvas=Image.new('RGB',(336,336),'white')
        for i,c in enumerate(['blue','yellow','red','green']):
            left=(i%2)*168;top=(i//2)*168
            canvas.paste(c,(left,top,left+168,top+168))
        buf=io.BytesIO()
        canvas.save(buf,format='PNG')
        ask('colors',[user([dict(type='image_url',image_url={'url':'data:image/png;base64,'+base64.b64encode(buf.getvalue()).decode()}),
                         dict(type='text',text='List the four quadrant colors in reading order, top left, top right, bottom left, bottom right. Four English words separated by spaces only.')])],48)

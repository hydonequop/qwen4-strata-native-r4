"""Generate the README's linear-scale time chart from paired.csv."""
from math import ceil
from pathlib import Path
from report import core, engines, load, metric

data = load()[0]
cases = [('代码改名 × 2',core['改名']),('两步工具与回答',core['工具链']),
         ('检索并恢复会话',core['会话']),('SQLite × 2',core['SQLite']),
         ('中文状态 × 2',core['中文状态'])]
pairs = [(name, [metric(data[e], ids)['seconds'] for e in engines]) for name,ids in cases]
maximum = 10*ceil(max(v for _,values in pairs for v in values)/10)
parts = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 940 458" width="940" height="458" role="img">',
         '<title>五组请求的累计用时对照，单位秒，越短越快</title>',
         '<rect width="940" height="458" fill="#f6f8fa" rx="14"/>',
         '<g font-family="Segoe UI,Arial,Microsoft YaHei,PingFang SC,sans-serif" font-size="16" fill="#17293e">']


def text(x, y, s, size=16, color='#17293e', weight='400', anchor='start'):
    parts.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" font-weight="{weight}" text-anchor="{anchor}">{s}</text>')


colors = ['#607590', '#00796b']
text(24, 36, '同题完成时间', 22, weight='700')
text(183, 35, '秒 · 越短越快', 16, '#50617a')
for x, label, c in zip((567,752), ('早期 Native','R4 v4.0.0'), colors):
    parts.append(f'<rect x="{x}" y="22" width="22" height="13" rx="3" fill="{c}"/>')
    text(x+30,35,label,17,weight='600')
for i in range(6):
    x=192+i*106
    parts.append(f'<path stroke="#d6dee6" d="M{x} 80V410"/>')
    text(x,71,str(i*maximum//5),14,'#556981',anchor='middle')
text(908,71,'耗时变化',14,'#556981',anchor='end')
for i,(label,(old,new)) in enumerate(pairs):
    y=85+i*66
    text(24,y+29,label,18,weight='600')
    for j,(t,c) in enumerate(zip((old,new),colors)):
        width=530*t/maximum
        parts.append(f'<rect x="192" y="{y+24*j}" width="{width:.2f}" height="17" rx="3" fill="{c}"/>')
        text(round(202+width,2),y+15+24*j,f'{t:.2f}',16,c,'600')
    text(908,y+29,f'{new/old-1:+.1%}',19,colors[1] if new<old else '#984500','700','end')
text(24,438,'14 次请求中的 5 组  ·  同机单轮  ·  不含模型启动  ·  中文状态题两版均未通过',15,'#50617a')
parts.append('</g></svg>')
Path(__file__).with_name('latency.svg').write_bytes(('\n'.join(parts)+'\n').encode())

"""Compare raw greedy tokens. Interpret only a bounded integer-expression grammar."""
import ast,json,operator,re,sys
from pathlib import Path
def verify(text):
    try:
        if len(text)>2048:return False
        tree=ast.parse(text.strip())
        if len(tree.body)!=1 or not isinstance(tree.body[0],ast.FunctionDef):return False
        func=tree.body[0]
        if (func.name!='ceil_div' or func.decorator_list or func.returns or
                ast.unparse(func.args)!='n, d' or len(func.body)!=1 or not isinstance(func.body[0],ast.Return)):
            return False
        if sum(1 for _ in ast.walk(tree))>80:return False
        def calc(t):
            if isinstance(t,ast.Name):return {'n':n,'d':d}[t.id]
            if isinstance(t,ast.Constant) and type(t.value)==int and abs(t.value)<=1000:return t.value
            if isinstance(t,ast.UnaryOp):return {ast.USub:operator.neg,ast.UAdd:operator.pos}[type(t.op)](calc(t.operand))
            if isinstance(t,ast.BinOp):
                return {ast.Add:operator.add,ast.Sub:operator.sub,ast.FloorDiv:operator.floordiv}[type(t.op)](calc(t.left),calc(t.right))
            raise ValueError()
        for n in [*range(-100,101),2**120+1,-2**120-1]:
            for d in [*range(1,16),2**61+1]:
                if calc(func.body[0].value)!=-((-n)//d):return False
        return True
    except (KeyError,SyntaxError,ValueError,ArithmeticError,RecursionError):return False

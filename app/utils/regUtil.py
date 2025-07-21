# word_reg = r'.'
# 逗号：可能为同一主语，导致属性缺失
# word_reg = r'(?:(?!\,|\.|\;|，|。|；|、|<t[dh][^>]*>[^<]*</t[dh]>\s*<t[dh][^>]*>[^<]*</t[dh]>).)'
word_reg = r'(?:(?!\.|\;|。|；|、).)'
def get_disorder_reg(*args):
    reg = ''.join(rf'(?={word_reg}*{a})' for a in args) + rf'{word_reg}+'
    return reg

def get_order_reg(*args):
    reg = f'{word_reg}*?' + ''.join(rf'{a}{word_reg}*?' for a in args) + f'{word_reg}*'
    return reg
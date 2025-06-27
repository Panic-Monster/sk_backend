
TABLE_STYLE = 'width:100%; border-collapse:collapse; border:1px solid black; margin: 10px 0;'
TH_STYLE = 'font-family: 方正仿宋_GBK, serif; font-size: 12pt; padding: 5px; text-align: center; font-weight: bold; background-color: #f6f8fa;'
TD_STYLE = 'font-family: 方正仿宋_GBK, serif; font-size: 10.5pt; padding: 5px; text-align: center;'
def table(*args):
    if len(args) == 0:
        return ''
    table_body = ''
    for arg in args:
        table_body += '<tr><td>{}</td></tr>'.format('</td><td>'.join(str(a) for a in arg))
    return f'<table style="border-collapse: collapse; width: 100%;">{table_body}</table>'

def img(src: str, alt: str = ''):
    return '<img src="%s" %s/>' % (src, '' if alt.strip() == '' else f'alt={alt} ')

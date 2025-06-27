from enum import Enum, auto

class BMOperateEnum(Enum):
    RUNSE = '润色'
    KUOXIE = '扩写'
    TUILI = '推理'

# print(BMOperateEnum.RUNSE.value)   # 输出: 1
# print(BMOperateEnum.KUOXIE.value) # 输出: 2
# print(BMOperateEnum.TUILI.value)  # 输出: 3
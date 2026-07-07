# 武陵人士专属背单词软件

- 词书： CET-4 
- 顺序：随机生成
- 记忆：没有记忆
- 定时：三分钟自动切换，空格切换单词

## 功能 

### 透明背景， 放到白色背景下，即只显示单词

#### 示例1：
<img width="484" height="820" alt="image" src="https://github.com/user-attachments/assets/2b6e1f7b-2c5c-44ca-ad9f-ed616c5783d5" />

#### 示例2：
<img width="1499" height="746" alt="image" src="https://github.com/user-attachments/assets/a46051df-fc3c-4463-ac3b-d4db8b7c03c7" />


## 打包

### uv / pyinstaller 的打包命令
```shell
 uv run pyinstaller main.py --windowed --name MyApp --add-data "data;data" --contents-directory "."
```
import time
import zipfile
import io
import json
import requests
import os
import uuid

token = "eyJ0eXBlIjoiSldUIiwiYWxnIjoiSFM1MTIifQ.eyJqdGkiOiIzODcwMjI0NSIsInJvbCI6IlJPTEVfUkVHSVNURVIiLCJpc3MiOiJPcGVuWExhYiIsImlhdCI6MTc4MTEwMzA2MSwiY2xpZW50SWQiOiJsa3pkeDU3bnZ5MjJqa3BxOXgydyIsInBob25lIjoiMTgyNDAwMjQ2OTgiLCJvcGVuSWQiOm51bGwsInV1aWQiOiJlOTA5OWEyNy1hMmU4LTQ5ZWUtYWVlMi04MWMzMDI5NTBkN2QiLCJlbWFpbCI6IiIsImV4cCI6MTc4ODg3OTA2MX0.j3snX0tzJFMzH3vLv0qn4y14mf5_Ld2nr-DCtaTazEsIiYPJjAlPkY_k0vOWex1m69uw-28tkdIrM3Vjpgpv-w"
header = {
    "Content-Type": "application/json",
    "Authorization": f"Bearer {token}"
}

def process_files(data_dir):
    """
    读取指定目录下的所有以 '.docx'、'.doc' 和 '.pdf' 结尾的文件，并生成每个文件的信息。

    Args:
        data_dir (str): 要读取的目录路径。

    Returns:
        tuple: 包含两个元素的元组：
            - dict: 以文件名称和唯一标识符为键值的字典，格式如下：
                {
                    "files": [
                        {"name": "file_name.ext", "data_id": "unique_id"}
                    ]
                }
            - list: 文件名称列表，包含所有 '.docx'、'.doc' 和 '.pdf' 文件。

    Raises:
        OSError: 如果无法访问指定的目录，则可能会引发此错误。

    Example:
        result, file_paths = process_files('path/to/directory')
        print(result)
        print(file_paths)
    """
    files_info = []  # 用于存储文件的信息
    file_paths = []  # 用于存储文件名称

    # 遍历目录中的文件
    for root, dirs, files in os.walk(data_dir):
        for file in files:
            # 检查文件的扩展名是否是 '.docx'、'.doc' 或 '.pdf'
            if file.endswith((".docx", ".doc", ".pdf")):
                # 获取文件的绝对路径
                file_path = os.path.join(root, file)
                file_paths.append(file_path)

                # 生成一个唯一的 data_id
                data_id = str(uuid.uuid4())

                # 添加文件信息到 files_info
                files_info.append({
                    "name": file,
                    "data_id": data_id
                })


    return files_info, file_paths


def download_specific_file_from_zip(url):
    # 下载 ZIP 文件到内存中
    response = requests.get(url)
    response.raise_for_status()

    # 使用 io.BytesIO 将下载内容作为字节流处理
    with io.BytesIO(response.content) as zip_stream:
        # 打开并读取 ZIP 文件
        with zipfile.ZipFile(zip_stream) as zip_file:
            # 查看 ZIP 文件中的所有文件名
            for file_name in zip_file.namelist():
                # 查找以 model.json 结尾的文件
                if file_name.endswith('model.json'):
                    with zip_file.open(file_name) as file:
                        # 读取文件内容并解码为字符串
                        content = file.read().decode('utf-8')
                        # 解析 JSON 内容
                        try:
                            json_content = json.loads(content)
                            print(f"找到文件: {file_name}, 大小: {len(content)} bytes, 内容解析成功")
                            return json_content
                        except json.JSONDecodeError as e:
                            print(f"解析 JSON 错误: {str(e)}")
                            return None
    return None  # 如果没有找到文件或解析失败

def extract_titles(data):
    titles = []
    for section in data:
        for item in section:
            if item["type"] == "title":
                titles.append(item["content"])
    return {"titles": titles}

def save_titles_to_file(titles, output_dir, file_name):
    # 确保输出目录存在
    os.makedirs(output_dir, exist_ok=True)


    # 构建完整的文件路径
    file_path = os.path.join(output_dir, f"{file_name[:-4]}-minerU.json")

    # 将标题信息保存为JSON格式的文件
    with open(file_path, 'w', encoding='utf-8') as file:
        json.dump(titles, file, ensure_ascii=False, indent=2)

    print(f"文件 {file_path} 已保存。")


def batch_post_task(file_dir):
    url = "https://mineru.net/api/v4/file-urls/batch"
    files_info, file_paths = process_files(file_dir)
    data = {
        "files": files_info,
        "model_version": "vlm"
    }

    try:
        response = requests.post(url, headers=header, json=data)
        if response.status_code == 200:
            result = response.json()
            print("*" * 20 + "post task response" + "*" * 20)
            print('response success. result:{}'.format(result))
            if result["code"] == 0:
                batch_id = result["data"]["batch_id"]
                urls = result["data"]["file_urls"]
                #print('batch_id:{},urls:{}'.format(batch_id, urls))
                print("*" * 20 + "post file" + "*" * 20)
                for i in range(0, len(urls)):
                    with open(file_paths[i], 'rb') as f:
                        res_upload = requests.put(urls[i], data=f)
                        if res_upload.status_code == 200:
                            print(f"{file_paths[i]} upload success")
                        else:
                            print(f"{file_paths[i]} upload failed")
            else:
                print('apply upload url failed,reason:{}'.format(result.msg))
        else:
            print('response not success. status:{} ,result:{}'.format(response.status_code, response))
    except Exception as err:
        print(err)
        return 0, 0

    return batch_id, len(file_paths)


def batch_get_result(batch_id):
    url = f"https://mineru.net/api/v4/extract-results/batch/{batch_id}"
    res = requests.get(url, headers=header)
    return res.json()


if __name__ == '__main__':
    result = {}
    cnt = 0
    data_dir = "/Users/ruanzheng/pythonCode/RAG/ocr_title_eval/parser_data"
    output_dir = "/Users/ruanzheng/pythonCode/RAG/ocr_title_eval/parser_data/jsondata"
    batch_id, file_num = batch_post_task(data_dir)
    print("*" * 20 + "batch get result" + "*" * 20)
    while True:
        res = batch_get_result(batch_id)
        if res["code"] == 0:
            data = res["data"]
            for item in data['extract_result']:
                if item['state'] == 'done' and item['file_name'] not in result:
                    result[item['file_name']] = item['full_zip_url']
                    cnt += 1
                else:
                    print('file: %s state:%s' % (item['file_name'], item['state']))
        if cnt == file_num:
            break

        time.sleep(5)
    print("*" * 20 + "result download urls" + "*" * 20)
    print(result)

    print("*" * 20 + "process file to json" + "*" * 20)
    for file_name, url in result.items():
        raw_content = download_specific_file_from_zip(url)
        titles = extract_titles(raw_content)
        save_titles_to_file(titles, output_dir, file_name)







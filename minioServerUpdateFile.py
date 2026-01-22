import os
from minio import Minio
from minio.error import S3Error, InvalidResponseError
import io
from typing import Tuple, Dict

class MinioStringReplacer:
    def __init__(self, minio_endpoint: str, access_key: str, secret_key: str, secure: bool = False):
        """
        初始化MinIO字符串替换器
        :param minio_endpoint: MinIO服务地址 (例如: 127.0.0.1:9000)
        :param access_key: 登录用户名
        :param secret_key: 登录密码
        :param secure: 是否使用HTTPS，默认False
        """
        try:
            self.client = Minio(
                minio_endpoint,
                access_key=access_key,
                secret_key=secret_key,
                secure=secure
            )
            # 测试连接
            self.client.list_buckets()
            print("✅ 成功连接到MinIO服务器")
        except Exception as e:
            raise ConnectionError(f"❌ 连接MinIO失败: {str(e)}")

    def scan_and_replace(self, bucket_name: str, target_prefix: str, old_str: str, new_str: str) -> Dict[str, int]:
        """
        扫描指定目录下的markdown文件并替换字符串
        :param bucket_name: MinIO桶名
        :param target_prefix: 目标目录前缀 (例如: data/files/)
        :param old_str: 要替换的旧字符串
        :param new_str: 替换后的新字符串
        :return: 统计结果字典
        """
        # 初始化统计数据
        stats = {
            "total_files_scanned": 0,    # 扫描的markdown文件总数
            "files_skipped": 0,          # 跳过的非markdown文件数
            "files_modified": 0,         # 修改成功的文件数
            "files_failed": 0,           # 修改失败的文件数
            "replace_success_count": 0,  # 成功替换次数
            "replace_failed_count": 0    # 失败替换次数
        }

        if not target_prefix.endswith('/'):
            target_prefix += '/'

        try:
            # 列出指定前缀下的所有对象（递归）
            objects = self.client.list_objects(
                bucket_name,
                prefix=target_prefix,
                recursive=True
            )

            for obj in objects:
                # 跳过目录（MinIO中目录也是对象，大小为0）
                if obj.size == 0:
                    continue

                file_path = obj.object_name
                # 新增：只处理markdown文件（.md后缀）
                if not file_path.lower().endswith('.md'):
                    stats["files_skipped"] += 1
                    print(f"\nℹ️  跳过非markdown文件: {file_path}")
                    continue

                # 仅统计markdown文件
                stats["total_files_scanned"] += 1
                print(f"\n正在处理markdown文件: {file_path}")

                try:
                    # 1. 下载文件内容
                    response = self.client.get_object(bucket_name, file_path)
                    content = response.read().decode('utf-8')  # 假设文件是UTF-8编码
                    response.close()
                    response.release_conn()

                    # 2. 统计匹配次数并替换
                    match_count = content.count(old_str)
                    if match_count > 0:
                        new_content = content.replace(old_str, new_str)
                        
                        # 3. 将修改后的内容写回原路径
                        self.client.put_object(
                            bucket_name,
                            file_path,
                            io.BytesIO(new_content.encode('utf-8')),
                            length=len(new_content.encode('utf-8'))
                        )
                        
                        stats["files_modified"] += 1
                        stats["replace_success_count"] += match_count
                        print(f"✅ 成功替换 {match_count} 处字符串")
                    else:
                        print(f"ℹ️  文件中未找到要替换的字符串: {old_str}")

                except Exception as e:
                    stats["files_failed"] += 1
                    stats["replace_failed_count"] += match_count if 'match_count' in locals() else 0
                    print(f"❌ 处理文件 {file_path} 失败: {str(e)}")

        except S3Error as e:
            raise Exception(f"MinIO操作错误: {e}")

        return stats

def get_user_input(prompt: str, required: bool = True) -> str:
    """
    获取用户输入，处理空值
    :param prompt: 提示信息
    :param required: 是否必填
    :return: 用户输入的字符串
    """
    while True:
        user_input = input(prompt).strip()
        if not required or user_input:
            return user_input
        print("❌ 输入不能为空，请重新输入！")

def main():
    """主函数"""
    print("=" * 60)
    print("         MinIO Markdown文件字符串批量替换工具")
    print("=" * 60)

    # 1. 获取MinIO连接配置
    print("\n📌 请输入MinIO连接配置：")
    minio_endpoint = get_user_input("MinIO地址 (例如: 127.0.0.1:9000): ")
    access_key = get_user_input("登录用户名: ")
    secret_key = get_user_input("登录密码: ")
    secure_input = get_user_input("是否使用HTTPS (y/n，默认n): ", required=False)
    secure = secure_input.lower() == 'y'

    # 2. 初始化MinIO客户端
    try:
        replacer = MinioStringReplacer(minio_endpoint, access_key, secret_key, secure)
    except ConnectionError as e:
        print(e)
        return

    # 3. 获取替换配置
    print("\n📌 请输入替换配置：")
    bucket_name = get_user_input("MinIO桶名: ")
    target_prefix = get_user_input("目标目录路径 (例如: data/docs/): ")
    old_str = get_user_input("要替换的旧字符串: ")
    new_str = get_user_input("替换后的新字符串: ")

    # 4. 确认操作
    print("\n⚠️  即将执行以下操作：")
    print(f"   - 扫描桶: {bucket_name} 下的目录: {target_prefix}")
    print(f"   - 仅处理Markdown(.md)文件")
    print(f"   - 将文件中的 '{old_str}' 替换为 '{new_str}'")
    confirm = get_user_input("确认执行？(y/n): ")
    if confirm.lower() != 'y':
        print("🚫 操作已取消")
        return

    # 5. 执行扫描和替换
    print("\n🔍 开始扫描并替换Markdown文件...")
    try:
        stats = replacer.scan_and_replace(bucket_name, target_prefix, old_str, new_str)

        # 6. 输出统计结果
        print("\n" + "=" * 60)
        print("📊 替换操作统计结果：")
        print(f"   - 扫描的Markdown文件总数: {stats['total_files_scanned']}")
        print(f"   - 跳过的非Markdown文件数: {stats['files_skipped']}")
        print(f"   - 修改成功的文件数: {stats['files_modified']}")
        print(f"   - 修改失败的文件数: {stats['files_failed']}")
        print(f"   - 成功替换字符串次数: {stats['replace_success_count']}")
        print(f"   - 失败替换字符串次数: {stats['replace_failed_count']}")
        print("=" * 60)

    except Exception as e:
        print(f"\n❌ 执行过程中出错: {str(e)}")

if __name__ == "__main__":
    main()

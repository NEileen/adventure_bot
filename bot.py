import nonebot
from nonebot.adapters.onebot.v11 import Adapter as OneBotAdapter

from adventure.config import config


def main():
    nonebot.init()
    driver = nonebot.get_driver()

    driver.register_adapter(OneBotAdapter)

    nonebot.load_plugin("adventure.handlers")
    nonebot.load_plugin("adventure.soup_handler")

    nonebot.run(
        host=config.host,
        port=config.port,
    )


if __name__ == "__main__":
    main()

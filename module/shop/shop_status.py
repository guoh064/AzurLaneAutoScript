import module.config.server as server
from module.config.resource import record_resources
from module.ocr.ocr import Digit
from module.shop.assets import *
from module.ui.ui import UI

if server.server != 'jp':
    OCR_SHOP_GEMS = Digit(SHOP_GEMS, letter=(255, 243, 82), name='OCR_SHOP_GEMS')
else:
    OCR_SHOP_GEMS = Digit(SHOP_GEMS, letter=(190, 180, 82), name='OCR_SHOP_GEMS')
# UI update in 20250814, but server TW is still old UI.
if server.server == 'jp':
    OCR_SHOP_GOLD_COINS = Digit(SHOP_OCR_BALANCE, letter=(110, 120, 130), name='OCR_SHOP_GOLD_COINS')
    OCR_SHOP_MEDAL = Digit(SHOP_OCR_BALANCE, letter=(110, 120, 130), name='OCR_SHOP_MEDAL')
    OCR_SHOP_MERIT = Digit(SHOP_OCR_BALANCE, letter=(110, 120, 130), name='OCR_SHOP_MERIT')
    OCR_SHOP_GUILD_COINS = Digit(SHOP_OCR_BALANCE, letter=(110, 120, 130), name='OCR_SHOP_GUILD_COINS')
    OCR_SHOP_CORE = Digit(SHOP_OCR_BALANCE, letter=(110, 120, 130), name='OCR_SHOP_CORE')
else:
    OCR_SHOP_GOLD_COINS = Digit(SHOP_OCR_BALANCE, letter=(100, 100, 100), name='OCR_SHOP_GOLD_COINS')
    OCR_SHOP_MEDAL = Digit(SHOP_OCR_BALANCE, letter=(100, 100, 100), name='OCR_SHOP_MEDAL')
    OCR_SHOP_MERIT = Digit(SHOP_OCR_BALANCE, letter=(100, 100, 100), name='OCR_SHOP_MERIT')
    OCR_SHOP_GUILD_COINS = Digit(SHOP_OCR_BALANCE, letter=(100, 100, 100), name='OCR_SHOP_GUILD_COINS')
    OCR_SHOP_CORE = Digit(SHOP_OCR_BALANCE, letter=(100, 100, 100), name='OCR_SHOP_CORE')

OCR_SHOP_VOUCHER = Digit(SHOP_VOUCHER, letter=(255, 255, 255), name='OCR_SHOP_VOUCHER')


class ShopStatus(UI):
    def _read_balance(self, key, ocr):
        amount = ocr.ocr(self.device.image)
        record_resources(self.config, **{key: amount})
        return amount

    def status_get_gold_coins(self):
        """
        Returns:
            int:

        Pages:
            in:
        """
        return self._read_balance('Coin', OCR_SHOP_GOLD_COINS)

    def status_get_gems(self):
        """
        Returns:
            int:

        Pages:
            in: page_shop, medal shop
        """
        return self._read_balance('Gem', OCR_SHOP_GEMS)

    def status_get_medal(self):
        """
        Returns:
            int:

        Pages:
            in: page_shop, medal shop
        """
        return self._read_balance('Medal', OCR_SHOP_MEDAL)

    def status_get_merit(self):
        """
        Returns:
            int:

        Pages:
            in: page_shop, merit shop
        """
        return self._read_balance('Merit', OCR_SHOP_MERIT)

    def status_get_guild_coins(self):
        """
        Returns:
            int:

        Pages:
            in: page_shop, guild shop
        """
        return self._read_balance('GuildCoin', OCR_SHOP_GUILD_COINS)

    def status_get_core(self):
        """
        Returns:
            int:

        Pages:
            in: page_shop, core shop
        """
        return self._read_balance('Core', OCR_SHOP_CORE)

    def status_get_voucher(self):
        """
        Returns:
            int:

        Pages:
            in: OpSi voucher shop
        """
        amount = OCR_SHOP_VOUCHER.ocr(self.device.image)
        return amount

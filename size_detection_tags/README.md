# Detekce velikosti knihy

Součástí katalogizačního procesu je i automatické měření výšky katalogizované jednotky. Tato informace je pak zahrnuta v 
RDA MARC21 záznamu v poli 300 (fyzický popis), podpoli $c (rozměr).

Rozměr se uvádí v celých centimetrech zaokrouhlených nahoru. Je-li výška menší než 10 cm, uvádí se rozměr přesně v milimetrech.


Pro správnou detekci rozměru je nutné položit na obálku / přebal / přední desky, zkrátka na povrch knihy tzv. "fiducial marker" (zjednodušený QR kód).
Tento kód má předem přesně definované rozměry a slouží tak jako referenční objekt, který je snadné rychle a přesně detekovat.

Pokud se následně podaří přesně detekovat kontury ohraničující knihu, můžeme pomocí známé velikosti obrázku kódu, vypočítat fyzické rozměry knihy.

> Upozornění: položíte-li marker vedle knihy namísto přímo na ni, může dojít ke zkreslení odhadu velikosti.

Příklady:

![priklad odhadu velikosti pomoci fiducial markeru](../image_examples/fyzicky_rozmer_foto.jpg)

![priklad odhadu velikosti pomoci fiducial markeru](../image_examples/fyzicky_rozmer_foto_2.jpg)

V souboru `30.0mm/size_detection_tag.pdf` naleznete šablonu pro tisk fiducial markeru. Je důležité, aby byl tento marker vytištěn v reálné velikosti (100% scale) a měl přesně 30 mm na každé straně.

Po vytisknutí zkontrolujte rozměry markeru pomocí pravítka, abyste se ujistili, že jsou správné. Pokud jsou rozměry správné, můžete marker použít pro detekci velikosti knihy podle výše uvedených pokynů.

Doporučujeme marker vystřihnout se zachováním centimetru nebo dvou bílého prostoru kolem něj, aby bylo možné zajistit, že bude dobře viditelný pro detekci a omylem neustřihnete jeho okraje.

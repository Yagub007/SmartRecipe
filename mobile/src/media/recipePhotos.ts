/**
 * Bundled, properly licensed recipe photos (Wikimedia Commons), keyed by recipe slug.
 * Generated from a reviewed selection: every photo was checked to show the named dish.
 * Recipes without a faithful photo intentionally have no entry and use the minimal fallback,
 * so a photo of a different dish is never shown. Bundling gives offline support and instant loads.
 * Licence terms (CC BY / CC BY-SA) require attribution: shown on the recipe screen via `photoCredit`.
 */

export interface PhotoCredit {
  author: string;
  license: string;
  licenseUrl: string;
  source: string;
}

export const recipePhotos: Record<string, number> = {
  'borshch-pisnyi': require('../../assets/recipes/borshch-pisnyi.jpg'),
  'deruny': require('../../assets/recipes/deruny.jpg'),
  'harbuzovyi-krem-sup': require('../../assets/recipes/harbuzovyi-krem-sup.jpg'),
  'hretskyi-salat': require('../../assets/recipes/hretskyi-salat.jpg'),
  'khumus': require('../../assets/recipes/khumus.jpg'),
  'krevetky-z-chasnykom': require('../../assets/recipes/krevetky-z-chasnykom.jpg'),
  'kuriachi-kotlety': require('../../assets/recipes/kuriachi-kotlety.jpg'),
  'kuriachyi-sup-z-lokshynoiu': require('../../assets/recipes/kuriachyi-sup-z-lokshynoiu.jpg'),
  'kurka-z-rysom-i-ovochamy': require('../../assets/recipes/kurka-z-rysom-i-ovochamy.jpg'),
  'makarony-z-syrom-zapecheni': require('../../assets/recipes/makarony-z-syrom-zapecheni.jpg'),
  'mlyntsi': require('../../assets/recipes/mlyntsi.jpg'),
  'olivie-z-kurkoiu': require('../../assets/recipes/olivie-z-kurkoiu.jpg'),
  'omlet-z-ovochamy': require('../../assets/recipes/omlet-z-ovochamy.jpg'),
  'ovocheve-rahu': require('../../assets/recipes/ovocheve-rahu.jpg'),
  'pasta-z-kurkoiu-i-syrom': require('../../assets/recipes/pasta-z-kurkoiu-i-syrom.jpg'),
  'pasta-z-tomatnym-sousom': require('../../assets/recipes/pasta-z-tomatnym-sousom.jpg'),
  'shakshuka': require('../../assets/recipes/shakshuka.jpg'),
  'smazhenyi-rys-z-yaitsem': require('../../assets/recipes/smazhenyi-rys-z-yaitsem.jpg'),
  'sochevychnyi-sup': require('../../assets/recipes/sochevychnyi-sup.jpg'),
  'syrnyky': require('../../assets/recipes/syrnyky.jpg'),
  'tofu-z-ovochamy': require('../../assets/recipes/tofu-z-ovochamy.jpg'),
  'tost-z-avokado-i-yaitsem': require('../../assets/recipes/tost-z-avokado-i-yaitsem.jpg'),
  'vinehret': require('../../assets/recipes/vinehret.jpg'),
  'vivsianka-z-bananom': require('../../assets/recipes/vivsianka-z-bananom.jpg'),
  'zapechena-kartoplia-z-chasnykom': require('../../assets/recipes/zapechena-kartoplia-z-chasnykom.jpg'),
  'zapechenyi-losos-z-ovochamy': require('../../assets/recipes/zapechenyi-losos-z-ovochamy.jpg'),
};

export const recipePhotoCredits: Record<string, PhotoCredit> = {
  'borshch-pisnyi': { author: "Calgary Reviews from Calgary, Canada", license: "CC BY 2.0", licenseUrl: "https://creativecommons.org/licenses/by/2.0", source: "https://commons.wikimedia.org/wiki/File:A_bowl_of_Borscht_soup,_made_from_beets_-_20130420-051-of-365_(8666575157).jpg" },
  'deruny': { author: "Antanana", license: "CC0", licenseUrl: "http://creativecommons.org/publicdomain/zero/1.0/deed.en", source: "https://commons.wikimedia.org/wiki/File:Veselka-Deruny-20250309_191355.jpg" },
  'harbuzovyi-krem-sup': { author: "PattayaPatrol", license: "CC BY-SA 4.0", licenseUrl: "https://creativecommons.org/licenses/by-sa/4.0", source: "https://commons.wikimedia.org/wiki/File:DSC_7126_Creamy_pumpkin_soup_garnished_with_a_swirl_of_cream_and_chopped_herbs_served_in_a_white_soup_cup.jpg" },
  'hretskyi-salat': { author: "cyclonebill", license: "CC BY-SA 2.0", licenseUrl: "https://creativecommons.org/licenses/by-sa/2.0", source: "https://commons.wikimedia.org/wiki/File:Flickr_-_cyclonebill_-_Gr%C3%A6sk_salat.jpg" },
  'khumus': { author: "Beyrouthhh at English Wikipedia", license: "CC BY 3.0", licenseUrl: "https://creativecommons.org/licenses/by/3.0", source: "https://commons.wikimedia.org/wiki/File:Lebanese_style_hummus.jpg" },
  'krevetky-z-chasnykom': { author: "Daderot", license: "CC0", licenseUrl: "http://creativecommons.org/publicdomain/zero/1.0/deed.en", source: "https://commons.wikimedia.org/wiki/File:Rock_shrimp_in_garlic_lemon_butter_sauce,_with_crostini_-_San_Francisco,_CA.jpg" },
  'kuriachi-kotlety': { author: "A.Savin", license: "CC BY-SA 3.0", licenseUrl: "https://creativecommons.org/licenses/by-sa/3.0", source: "https://commons.wikimedia.org/wiki/File:Pozharskaya_kotleta.jpg" },
  'kuriachyi-sup-z-lokshynoiu': { author: "Nichijyou123", license: "CC BY-SA 4.0", licenseUrl: "https://creativecommons.org/licenses/by-sa/4.0", source: "https://commons.wikimedia.org/wiki/File:Chicken_Noodle_Soup_US.jpg" },
  'kurka-z-rysom-i-ovochamy': { author: "HaJunkiyada", license: "CC BY-SA 4.0", licenseUrl: "https://creativecommons.org/licenses/by-sa/4.0", source: "https://commons.wikimedia.org/wiki/File:Liat_Portal_for_Foodie_Disorder_-_Grilled_chicken_with_rice_and_vegetables.jpg" },
  'makarony-z-syrom-zapecheni': { author: "Scott Veg", license: "CC BY 2.0", licenseUrl: "https://creativecommons.org/licenses/by/2.0", source: "https://commons.wikimedia.org/wiki/File:Baked_macaroni_and_cheese_close-up.jpg" },
  'mlyntsi': { author: "Shisma", license: "CC BY 4.0", licenseUrl: "https://creativecommons.org/licenses/by/4.0", source: "https://commons.wikimedia.org/wiki/File:Pancake_on_pan.jpg" },
  'olivie-z-kurkoiu': { author: "Jacek Halicki", license: "CC BY-SA 4.0", licenseUrl: "https://creativecommons.org/licenses/by-sa/4.0", source: "https://commons.wikimedia.org/wiki/File:2023_Sa%C5%82atka_jarzynowa_(1).jpg" },
  'omlet-z-ovochamy': { author: "HaJunkiyada", license: "CC BY-SA 4.0", licenseUrl: "https://creativecommons.org/licenses/by-sa/4.0", source: "https://commons.wikimedia.org/wiki/File:Liat_Portal_for_Foodie_Disorder_-_Israeli_omelet_with_chopped_salad_and_coleslaw.jpg" },
  'ovocheve-rahu': { author: "Tatiana Gerus from Brisbane, Australia", license: "CC BY 2.0", licenseUrl: "https://creativecommons.org/licenses/by/2.0", source: "https://commons.wikimedia.org/wiki/File:Friedvegggies.jpg" },
  'pasta-z-kurkoiu-i-syrom': { author: "Glen Edelson from ATLANTA, USA", license: "CC BY 2.0", licenseUrl: "https://creativecommons.org/licenses/by/2.0", source: "https://commons.wikimedia.org/wiki/File:Pasta_chicken_with_cream_sauce_(2382791628).jpg" },
  'pasta-z-tomatnym-sousom': { author: "naotakem", license: "CC BY 2.0", licenseUrl: "https://creativecommons.org/licenses/by/2.0", source: "https://commons.wikimedia.org/wiki/File:Spaghetti_with_a_minimalist_heirloom_tomato_and_basil_sauce.jpg" },
  'shakshuka': { author: "HaJunkiyada", license: "CC BY-SA 4.0", licenseUrl: "https://creativecommons.org/licenses/by-sa/4.0", source: "https://commons.wikimedia.org/wiki/File:Liat_Portal_for_Foodie_Disorder_-_Shakshuka_with_mozzarella_and_blue_cheese.jpg" },
  'smazhenyi-rys-z-yaitsem': { author: "Gary Dee", license: "CC BY-SA 4.0", licenseUrl: "https://creativecommons.org/licenses/by-sa/4.0", source: "https://commons.wikimedia.org/wiki/File:Fried_Rice_1_(Eggs_%26_Vegetables).jpg" },
  'sochevychnyi-sup': { author: "Whoisjohngalt", license: "CC BY-SA 4.0", licenseUrl: "https://creativecommons.org/licenses/by-sa/4.0", source: "https://commons.wikimedia.org/wiki/File:Bowl_of_lentil_soup_with_green_and_red_lentils.jpg" },
  'syrnyky': { author: "Tatyana Morozyuk, color processing by Off-shell", license: "CC BY-SA 3.0", licenseUrl: "https://creativecommons.org/licenses/by-sa/3.0", source: "https://commons.wikimedia.org/wiki/File:Syrniki6.jpg" },
  'tofu-z-ovochamy': { author: "NeoBatfreak", license: "CC BY-SA 4.0", licenseUrl: "https://creativecommons.org/licenses/by-sa/4.0", source: "https://commons.wikimedia.org/wiki/File:Stir-fry_spinach_with_tofu_-_Golden_white_jade_and_Green_Parrot_(%E8%8F%A0%E8%8F%9C%E7%82%92%E8%B1%86%E8%85%90_-_%E9%87%91%E9%91%B2%E7%99%BD%E7%8E%89%E6%9D%BF%EF%BC%8C%E7%B4%85%E5%98%B4%E7%B6%A0%E9%B8%9A%E5%93%A5)(1).jpg" },
  'tost-z-avokado-i-yaitsem': { author: "Luca Nebuloni from Milan, Italy", license: "CC BY 2.0", licenseUrl: "https://creativecommons.org/licenses/by/2.0", source: "https://commons.wikimedia.org/wiki/File:Avocado_toast_with_eggs_(28508171495).jpg" },
  'vinehret': { author: "Oleg Brovko", license: "CC BY-SA 2.0", licenseUrl: "https://creativecommons.org/licenses/by-sa/2.0", source: "https://commons.wikimedia.org/wiki/File:Vinaigrette_salad.jpg" },
  'vivsianka-z-bananom': { author: "Ella Olsson from Stockholm, Sweden", license: "CC BY 2.0", licenseUrl: "https://creativecommons.org/licenses/by/2.0", source: "https://commons.wikimedia.org/wiki/File:Banana_Oatmeal_Breakfast_Bowl_(44302857265).jpg" },
  'zapechena-kartoplia-z-chasnykom': { author: "Robert Loescher", license: "CC BY-SA 4.0", licenseUrl: "https://creativecommons.org/licenses/by-sa/4.0", source: "https://commons.wikimedia.org/wiki/File:Roasted_Garlic_Redskin_Potatoes.JPG" },
  'zapechenyi-losos-z-ovochamy': { author: "Gerda Arendt", license: "CC0", licenseUrl: "http://creativecommons.org/publicdomain/zero/1.0/deed.en", source: "https://commons.wikimedia.org/wiki/File:Steckenroth,_salmon_on_baked_vegetables.jpg" },
};

export function photoCredit(slug: string | null | undefined): string | null {
  const c = slug ? recipePhotoCredits[slug] : undefined;
  return c ? `Фото: ${c.author} · ${c.license} · Wikimedia Commons (кадровано)` : null;
}

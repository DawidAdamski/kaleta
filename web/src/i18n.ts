// SPDX-License-Identifier: AGPL-3.0-or-later
/** Texts from the app's own locale files. There is no second set of keys. */
import type { QuasarLanguage } from 'quasar';
import type en from '../../src/kaleta/i18n/locales/en.json';

interface Catalog {
  readonly [key: string]: string | Catalog;
}

type Leaves<T, Prefix extends string = ''> = {
  [K in keyof T & string]: T[K] extends string ? `${Prefix}${K}` : Leaves<T[K], `${Prefix}${K}.`>;
}[keyof T & string];

/** Every key of `en.json`: a key that does not exist is a compile error. */
export type MessageKey = Leaves<typeof en>;

const LOCALES = '../../src/kaleta/i18n/locales';
// Each language is a file of its own, loaded only when it is the member's.
const loaders = import.meta.glob<Catalog>('../../src/kaleta/i18n/locales/*.json', {
  import: 'default',
});

/** Quasar's own few texts, such as the name of a table's checkbox. English is built in. */
const quasarLoaders: Readonly<Record<string, () => Promise<{ default: QuasarLanguage }>>> = {
  pl: () => import('quasar/lang/pl.js'),
};

export async function quasarLanguage(language: string): Promise<QuasarLanguage | undefined> {
  return (await quasarLoaders[language]?.())?.default;
}

let catalog: Catalog = {};
let spoken = 'en';

/** Load a language; one that is not shipped becomes English, as on the server. */
export async function loadLanguage(language: string): Promise<void> {
  const own = loaders[`${LOCALES}/${language}.json`];
  const load = own ?? loaders[`${LOCALES}/en.json`];
  if (load === undefined) throw new Error('No locale files in this build');
  catalog = await load();
  spoken = own === undefined ? 'en' : language;
}

/** The language the texts are in, for how numbers are written. */
export function currentLanguage(): string {
  return spoken;
}

type Params = Readonly<Record<string, string | number>>;

/** The text for `key`, with `{name}` replaced from `params`. */
export function t(key: MessageKey, params: Params = {}): string {
  return translated(key, params) ?? key;
}

/** One piece of a text cut by `tParts`: words, or the name of the value that goes there. */
export type TextPart = { readonly text: string } | { readonly param: string };

/**
 * The text for `key` cut at its `{name}` places, for a template that sets the values
 * apart from the words, as in "Showing **1–50** of **1 284**".
 */
export function tParts(key: MessageKey): TextPart[] {
  return t(key)
    .split(/(\{\w+\})/)
    .filter((piece) => piece !== '')
    .map((piece) => {
      const name = /^\{(\w+)\}$/.exec(piece)?.[1];
      return name === undefined ? { text: piece } : { param: name };
    });
}

/** The same for a key that comes from the API, which may name one this build does not have. */
export function translated(key: string, params: Params = {}): string | undefined {
  let node: string | Catalog | undefined = catalog;
  for (const part of key.split('.')) {
    node = typeof node === 'object' ? node[part] : undefined;
  }
  if (typeof node !== 'string') return undefined;
  return node.replace(/\{(\w+)\}/g, (match, name: string) => String(params[name] ?? match));
}

/** A key with the three plural forms of `plural_key` in `kaleta/i18n`, without its suffix. */
export type PluralKey = {
  [K in MessageKey]: K extends `${infer Prefix}_many`
    ? `${Prefix}_one` extends MessageKey
      ? `${Prefix}_few` extends MessageKey
        ? Prefix
        : never
      : never
    : never;
}[MessageKey];

/**
 * The text of `prefix` in the form `count` needs, by the rule of `plural_key` on the
 * server: 1 is `one`; a count ending in 2 to 4 is `few`, except 12 to 14; the rest `many`.
 */
export function tPlural(prefix: PluralKey, count: number, params: Params = {}): string {
  const tens = count % 100;
  const form =
    count === 1
      ? 'one'
      : [2, 3, 4].includes(count % 10) && !(tens >= 12 && tens <= 14)
        ? 'few'
        : 'many';
  return t(`${prefix}_${form}`, { count, ...params });
}

// SPDX-License-Identifier: AGPL-3.0-or-later
import { onBeforeUnmount, onMounted, shallowReactive, type Ref } from 'vue';

type Claim = (field: string, message: string) => boolean;

const claims = new Set<Claim>();

/** Gives an API refusal to the open form that has `field`. False: nobody took it. */
export function claimedByForm(field: string | undefined, message: string): boolean {
  if (field === undefined) return false;
  return [...claims].some((claim) => claim(field, message));
}

/**
 * The errors of a form, by field name, as the API names them. While the form is
 * `open`, `reportFailure` puts a refusal here instead of in a toast. Call
 * `clear` before each attempt.
 *
 * A form whose fields come and go, such as the lines of a list
 * (`variable_lines.0.amount`), gives `names` as a function: it is asked at each refusal.
 */
export function useFieldErrors<Name extends string>(
  names: readonly Name[] | (() => readonly Name[]),
  open: Ref<boolean>,
) {
  const errors = shallowReactive<Partial<Record<Name, string>>>({});
  const known = (): readonly Name[] => (typeof names === 'function' ? names() : names);

  function claim(field: string, message: string): boolean {
    const name = known().find((each) => each === field);
    if (name === undefined || !open.value) return false;
    Object.assign(errors, { [name]: message });
    return true;
  }

  /** All errors, or those of the fields `which` picks: what one request is about. */
  function clear(which: (name: string) => boolean = () => true): void {
    for (const name of Object.keys(errors)) {
      if (which(name)) Reflect.deleteProperty(errors, name);
    }
  }

  /** The props of a Quasar field. `null` rather than false: false keeps room for a message. */
  function errorProps(name: Name): { error: true | null; errorMessage: string } {
    const message: string | undefined = errors[name];
    return { error: message === undefined ? null : true, errorMessage: message ?? '' };
  }

  onMounted(() => claims.add(claim));
  onBeforeUnmount(() => claims.delete(claim));
  return { clear, errorProps };
}

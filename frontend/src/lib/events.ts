import type { SyntheticEvent } from "react";

/** Événement de soumission d'un formulaire (remplace l'alias `FormEvent`, déprécié). */
export type FormSubmitEvent = SyntheticEvent<HTMLFormElement, SubmitEvent>;

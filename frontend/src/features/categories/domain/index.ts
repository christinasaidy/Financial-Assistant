/** A category the user can pick (POST /categories answers with the new one). */
export type Category = { id: number; name: string };

/** Why a category could not be created, in terms the sheet can act on. The data layer turns HTTP failures into these. */
export type CategoriesErrorCode =
  /** The phone could not reach the backend. */
  | 'network'
  /** The backend refused the name (a clash, too long, too many) and sent a sentence saying why. */
  | 'rejected'
  /** The backend answered with an error, or with something the app cannot read. */
  | 'unexpected';

export class CategoriesError extends Error {
  readonly code: CategoriesErrorCode;

  constructor(code: CategoriesErrorCode, message: string) {
    super(message);
    this.name = 'CategoriesError';
    this.code = code;
  }
}

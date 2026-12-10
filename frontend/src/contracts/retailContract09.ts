import type { PaginatedResponse } from '../types/api';
import { getPageCount } from '../utils/paginationMath';

export function hasNextPage09<T>(resp: PaginatedResponse<T>): boolean {
  return resp.page < getPageCount(resp.total, resp.page_size);
}

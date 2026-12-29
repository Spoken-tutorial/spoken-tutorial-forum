# The links in the table heads offer sorting by two columns at most. Without a limit there are 17 million different
# addresses for every page of every list, and robots try them all.
MAX_SORT_COLUMNS = 2


class SortableHeader(object):
    def __init__(self, name, sortable, verbose_name='', class_name='', attribs=''):
        self.name = name
        self.sortable = sortable
        self.verbose_name = verbose_name
        self.ordering = ''
        self.removable = ''
        self.class_name = class_name
        self.sort_type = ''
        self.order = 0
        self.attribs = attribs


def get_field_index(raw_get_data, columns=range(1, 9)):
    """'3.-1' becomes [3, -1]. None if there is no sorting, or if it is not understood: then the list keeps its usual order."""
    if raw_get_data:
        try:
            field_index = [int(index) for index in raw_get_data.split('.')]
        except ValueError:
            return None
        if all(abs(index) in columns for index in field_index):
            return field_index
    return None


def get_sorted_list(request, obj, fields_list, raw_get_data):
    field_index = get_field_index(raw_get_data)
    sort_order = []
    if field_index:
        for index in field_index:
            field = fields_list[abs(index)]
            if field.sortable:
                sort_order.append(('-' if index < 0 else '') + field.name)
    if sort_order:
        return obj.order_by(*sort_order, 'id')     # id: rows that are equal keep their place from page to page
    return obj


def get_ordering(ordering, unsigned_index, signed_index, sign_to_add):
    order_string = ''
    flag = 1
    removable = ''
    if ordering:
        for order in ordering:
            if order == signed_index:
                if order_string:
                    order_string = str(order * -1) + '.' + order_string
                else:
                    order_string = str(order * -1)
                flag = 0
            else:
                if order_string:
                    order_string = order_string + '.'
                order_string = order_string + str(order)
                if removable:
                    removable = removable + '.'
                removable = removable + str(order)
    if flag:
        if order_string:
            order_string = '.' + order_string
        order_string = sign_to_add + str(unsigned_index) + order_string
        removable = None
    order_string = '.'.join(order_string.split('.')[:MAX_SORT_COLUMNS])
    if removable:
        removable = '.'.join(removable.split('.')[:MAX_SORT_COLUMNS])
    return order_string, removable


def get_sortable_header(header, ordering, getValue):
    descending_list = []
    ascending_list = []
    if ordering:
        counter = 1
        for order in ordering:
            if order < 0:
                header[order * -1].order = counter
                descending_list.append(header[order * -1].name)
            else:
                header[order].order = counter
                ascending_list.append(header[order].name)
            counter = counter + 1
    header_len = len(header) + 1
    headers = []
    for row in range(header_len):
        if row == 0:
            continue
        class_name = 'col-' + header[row].name
        signed_index = row
        if header[row].sortable:
            class_name = class_name + ' sortable'
            sign_str = ''
            if header[row].name in ascending_list:
                sign_str = '-'
                class_name = 'sorted ascending ' + class_name
                header[row].sort_type = 'ascending'
            elif header[row].name in descending_list:
                class_name = 'sorted descending ' + class_name
                header[row].sort_type = 'descending'
                signed_index = signed_index * -1
            header[row].ordering, header[row].removable = get_ordering(ordering, row, signed_index, sign_str)
            header[row].class_name = header[row].class_name + ' ' + class_name
        headers.append(header[row])
    context = {
        'headers': headers,
        'getValue': getValue
    }
    return context


def format_raw_data(raw_data):
    str_rows = raw_data.split('\n')
    formatted_data = ''
    for str_row in str_rows:
        if str_row:
            formatted_data += '<p>' + str_row + '</p>'
    return formatted_data

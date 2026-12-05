module cache_controller(
    input clk,
    input rst_n,
    input req_valid,
    input req_write,
    input [15:0] req_addr,
    input [31:0] req_wdata,
    output reg [31:0] req_rdata,
    output reg req_ready,
    output reg req_hit,
    output reg [15:0] mem_addr,
    output reg [31:0] mem_wdata,
    input [31:0] mem_rdata,
    output reg mem_rd,
    output reg mem_wr,
    input mem_ack
);
    localparam IDLE      = 4'b0000;
    localparam TAG_CHECK = 4'b0001;
    localparam HIT_READ  = 4'b0010;
    localparam HIT_WRITE = 4'b0011;
    localparam MISS_EVICT= 4'b0100;
    localparam EVICT_WAIT= 4'b0101;
    localparam FILL_REQ  = 4'b0110;
    localparam FILL_WAIT = 4'b0111;
    localparam FILL_DONE = 4'b1000;
    localparam RESPOND   = 4'b1001;
    localparam ERROR     = 4'b1010;

    parameter CACHE_LINES = 16;
    parameter TAG_WIDTH = 8;
    parameter INDEX_WIDTH = 4;

    reg [3:0] state, next_state;

    reg [31:0] data_array [0:CACHE_LINES-1];
    reg [TAG_WIDTH-1:0] tag_array [0:CACHE_LINES-1];
    reg valid_array [0:CACHE_LINES-1];
    reg dirty_array [0:CACHE_LINES-1];

    reg [TAG_WIDTH-1:0] req_tag;
    reg [INDEX_WIDTH-1:0] req_index;
    reg tag_match;
    reg line_valid;
    reg line_dirty;
    reg [31:0] evict_data;
    reg [2:0] wait_counter;

    integer i;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            state <= IDLE;
            req_rdata <= 0; req_ready <= 0; req_hit <= 0;
            mem_addr <= 0; mem_wdata <= 0;
            mem_rd <= 0; mem_wr <= 0;
            req_tag <= 0; req_index <= 0;
            tag_match <= 0; line_valid <= 0; line_dirty <= 0;
            evict_data <= 0; wait_counter <= 0;
            for (i = 0; i < CACHE_LINES; i = i + 1) begin
                data_array[i] <= 32'b0;
                tag_array[i] <= 0;
                valid_array[i] <= 0;
                dirty_array[i] <= 0;
            end
        end else begin
            state <= next_state;
            req_ready <= 0;
            mem_rd <= 0;
            mem_wr <= 0;

            case (state)
                IDLE: begin
                    if (req_valid) begin
                        req_tag <= req_addr[15:8];
                        req_index <= req_addr[7:4];
                    end
                end
                TAG_CHECK: begin
                    line_valid <= valid_array[req_index];
                    tag_match <= (tag_array[req_index] == req_tag);
                    line_dirty <= dirty_array[req_index];
                    evict_data <= data_array[req_index];
                end
                HIT_READ: begin
                    req_rdata <= data_array[req_index];
                    req_hit <= 1;
                    req_ready <= 1;
                end
                HIT_WRITE: begin
                    data_array[req_index] <= req_wdata;
                    dirty_array[req_index] <= 1;
                    req_hit <= 1;
                    req_ready <= 1;
                end
                MISS_EVICT: begin
                    mem_addr <= {tag_array[req_index], req_index, 4'b0};
                    mem_wdata <= evict_data;
                    mem_wr <= 1;
                    wait_counter <= 0;
                end
                EVICT_WAIT: begin
                    if (mem_ack) begin
                        dirty_array[req_index] <= 0;
                    end
                    wait_counter <= wait_counter + 1;
                end
                FILL_REQ: begin
                    mem_addr <= req_addr;
                    mem_rd <= 1;
                    wait_counter <= 0;
                end
                FILL_WAIT: begin
                    wait_counter <= wait_counter + 1;
                end
                FILL_DONE: begin
                    data_array[req_index] <= mem_rdata;
                    tag_array[req_index] <= req_tag;
                    valid_array[req_index] <= 1;
                    dirty_array[req_index] <= req_write;
                    if (req_write)
                        data_array[req_index] <= req_wdata;
                end
                RESPOND: begin
                    req_rdata <= data_array[req_index];
                    req_hit <= 0;
                    req_ready <= 1;
                end
                ERROR: begin
                    req_ready <= 1;
                    req_hit <= 0;
                end
            endcase
        end
    end

    always @(*) begin
        case (state)
            IDLE:       next_state = req_valid ? TAG_CHECK : IDLE;
            TAG_CHECK: begin
                if (line_valid && tag_match)
                    next_state = req_write ? HIT_WRITE : HIT_READ;
                else if (line_valid && line_dirty)
                    next_state = MISS_EVICT;
                else
                    next_state = FILL_REQ;
            end
            HIT_READ:   next_state = IDLE;
            HIT_WRITE:  next_state = IDLE;
            MISS_EVICT: next_state = EVICT_WAIT;
            EVICT_WAIT: next_state = mem_ack ? FILL_REQ : EVICT_WAIT;
            FILL_REQ:   next_state = FILL_WAIT;
            FILL_WAIT:  next_state = mem_ack ? FILL_DONE : FILL_WAIT;
            FILL_DONE:  next_state = RESPOND;
            RESPOND:    next_state = IDLE;
            ERROR:      next_state = IDLE;
            default:    next_state = IDLE;
        endcase
    end
endmodule
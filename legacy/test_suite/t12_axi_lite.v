module axi_lite_slave(
    input clk,
    input rst_n,
    input [7:0] awaddr,
    input awvalid,
    output reg awready,
    input [31:0] wdata,
    input [3:0] wstrb,
    input wvalid,
    output reg wready,
    output reg [1:0] bresp,
    output reg bvalid,
    input bready,
    input [7:0] araddr,
    input arvalid,
    output reg arready,
    output reg [31:0] rdata,
    output reg [1:0] rresp,
    output reg rvalid,
    input rready
);
    localparam WR_IDLE    = 3'b000;
    localparam WR_ADDR    = 3'b001;
    localparam WR_DATA    = 3'b010;
    localparam WR_RESP    = 3'b011;
    localparam WR_DONE    = 3'b100;

    localparam RD_IDLE    = 3'b000;
    localparam RD_ADDR    = 3'b001;
    localparam RD_READ    = 3'b010;
    localparam RD_RESP    = 3'b011;
    localparam RD_DONE    = 3'b100;

    reg [2:0] wr_state, wr_next;
    reg [2:0] rd_state, rd_next;

    reg [31:0] reg_file [0:15];
    reg [7:0] wr_addr_reg;
    reg [7:0] rd_addr_reg;
    reg [31:0] wr_data_reg;
    reg [3:0] wr_strb_reg;

    integer i;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            wr_state <= WR_IDLE;
            awready <= 0; wready <= 0;
            bvalid <= 0; bresp <= 2'b00;
            wr_addr_reg <= 0; wr_data_reg <= 0;
            wr_strb_reg <= 0;
            for (i = 0; i < 16; i = i + 1)
                reg_file[i] <= 32'b0;
        end else begin
            wr_state <= wr_next;
            case (wr_state)
                WR_IDLE: begin
                    awready <= 0; wready <= 0;
                    bvalid <= 0;
                end
                WR_ADDR: begin
                    awready <= 1;
                    wr_addr_reg <= awaddr;
                end
                WR_DATA: begin
                    awready <= 0;
                    wready <= 1;
                    wr_data_reg <= wdata;
                    wr_strb_reg <= wstrb;
                end
                WR_RESP: begin
                    wready <= 0;
                    if (wr_addr_reg[7:6] == 2'b00) begin
                        if (wr_strb_reg[0]) reg_file[wr_addr_reg[5:2]][7:0]   <= wr_data_reg[7:0];
                        if (wr_strb_reg[1]) reg_file[wr_addr_reg[5:2]][15:8]  <= wr_data_reg[15:8];
                        if (wr_strb_reg[2]) reg_file[wr_addr_reg[5:2]][23:16] <= wr_data_reg[23:16];
                        if (wr_strb_reg[3]) reg_file[wr_addr_reg[5:2]][31:24] <= wr_data_reg[31:24];
                        bresp <= 2'b00;
                    end else begin
                        bresp <= 2'b10;
                    end
                    bvalid <= 1;
                end
                WR_DONE: begin
                    if (bready)
                        bvalid <= 0;
                end
            endcase
        end
    end

    always @(*) begin
        case (wr_state)
            WR_IDLE: wr_next = awvalid ? WR_ADDR : WR_IDLE;
            WR_ADDR: wr_next = WR_DATA;
            WR_DATA: wr_next = wvalid ? WR_RESP : WR_DATA;
            WR_RESP: wr_next = WR_DONE;
            WR_DONE: wr_next = (bready) ? WR_IDLE : WR_DONE;
            default: wr_next = WR_IDLE;
        endcase
    end

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            rd_state <= RD_IDLE;
            arready <= 0; rvalid <= 0;
            rdata <= 0; rresp <= 2'b00;
            rd_addr_reg <= 0;
        end else begin
            rd_state <= rd_next;
            case (rd_state)
                RD_IDLE: begin
                    arready <= 0; rvalid <= 0;
                end
                RD_ADDR: begin
                    arready <= 1;
                    rd_addr_reg <= araddr;
                end
                RD_READ: begin
                    arready <= 0;
                    if (rd_addr_reg[7:6] == 2'b00) begin
                        rdata <= reg_file[rd_addr_reg[5:2]];
                        rresp <= 2'b00;
                    end else begin
                        rdata <= 32'hDEADBEEF;
                        rresp <= 2'b10;
                    end
                end
                RD_RESP: begin
                    rvalid <= 1;
                end
                RD_DONE: begin
                    if (rready)
                        rvalid <= 0;
                end
            endcase
        end
    end

    always @(*) begin
        case (rd_state)
            RD_IDLE: rd_next = arvalid ? RD_ADDR : RD_IDLE;
            RD_ADDR: rd_next = RD_READ;
            RD_READ: rd_next = RD_RESP;
            RD_RESP: rd_next = RD_DONE;
            RD_DONE: rd_next = rready ? RD_IDLE : RD_DONE;
            default: rd_next = RD_IDLE;
        endcase
    end
endmodule